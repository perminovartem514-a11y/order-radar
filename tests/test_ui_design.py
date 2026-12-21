"""Тесты дизайна UI: обложка /start, fallback без фото, валидность HTML, карточки и экраны."""

from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import FSInputFile

from radar.handlers.menu import _send_start, cb_menu, cmd_start
from radar.main import BOT_COMMANDS
from radar.services import screens
from radar.services.cards import category_icon, render_card, render_taken_message
from radar.services.quick_filter import (
    CAT_AI,
    CAT_AUDIO,
    CAT_AUTO,
    CAT_BOTS,
    CAT_DESIGN,
    CAT_IMG,
    CAT_OTHER,
    CAT_SITE,
    CAT_SMM,
    CAT_TEXT,
    CAT_VIDEO,
)

TELEGRAM_HTML_TAGS = {"b", "i", "s", "u", "code", "pre", "a", "blockquote"}


class _TelegramHTMLValidator(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag not in TELEGRAM_HTML_TAGS:
            self.errors.append(f"Неподдерживаемый тег Telegram: <{tag}>")
        if tag == "a" and not dict(attrs).get("href"):
            self.errors.append("Тег <a> без href")
        self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"Несбалансированный </{tag}> при стеке {self.stack}")
            return
        self.stack.pop()


def assert_valid_telegram_html(text: str, *, max_len: int = 4096) -> None:
    assert len(text) <= max_len, f"Слишком длинный текст: {len(text)} > {max_len}"
    parser = _TelegramHTMLValidator()
    parser.feed(text)
    parser.close()
    assert not parser.errors, f"Ошибки HTML: {parser.errors}\n---\n{text}"
    assert not parser.stack, f"Незакрытые теги: {parser.stack}\n---\n{text}"


def test_assets_cover_and_avatar_present_and_compact():
    cover = screens.COVER_PATH
    avatar = screens.ASSETS_DIR / "avatar.jpg"
    assert cover.is_file(), "cover.jpg отсутствует"
    assert avatar.is_file(), "avatar.jpg отсутствует"
    assert cover.stat().st_size < 500 * 1024, f"cover.jpg слишком большой: {cover.stat().st_size}"
    assert cover.read_bytes()[:2] == b"\xff\xd8"
    assert avatar.read_bytes()[:2] == b"\xff\xd8"


def test_category_icons_cover_all_categories():
    expected = {
        CAT_BOTS: "🤖",
        CAT_AUTO: "⚡",
        CAT_AI: "🧠",
        CAT_SITE: "🌐",
        CAT_DESIGN: "🎨",
        CAT_IMG: "🎨",
        CAT_VIDEO: "🎬",
        CAT_AUDIO: "🎵",
        CAT_TEXT: "✍️",
        CAT_SMM: "📱",
        CAT_OTHER: "✨",
    }
    for cat, icon in expected.items():
        assert category_icon(cat) == icon


def test_render_card_all_states_and_html_validity():
    post = {
        "id": 42,
        "channel": "metaboxwork",
        "url": "https://t.me/metaboxwork/123",
        "posted_at": "2026-12-22T09:00:00+00:00",
        "text": "Нужен <b>бот</b> & парсер\nСделать бота для записи клиентов с оплатой <test>",
        "category": CAT_BOTS,
        "bucket": "A",
        "budget": "25 000 ₽",
        "deadline": "до пятницы",
        "contact_kind": "direct",
        "contact": "@client_demo",
        "contact_url": "https://t.me/client_demo",
    }
    draft = "Привет! Сделаю <бота> & парсер за 2 дня. Обсудим в переписке. Артём"
    until = datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc)

    for state in ("new", "remind", "snoozed", "taken", "skipped"):
        html_out = render_card(post, state, until, draft=draft, draft_source="GigaChat")
        assert_valid_telegram_html(html_out)
        if state in ("new", "remind", "snoozed"):
            assert "<blockquote>" in html_out
            assert "<code>" in html_out and "</code>" in html_out
            assert "Отклик (нажми, чтобы скопировать)" in html_out
            assert "💰 25 000 ₽" in html_out
            assert "⏳ Срок: до пятницы" in html_out

    # Очень длинный черновик с HTML-спецсимволами не ломает разметку и лимит 4096
    huge_draft = ("Привет <tag> & " * 400).strip()
    huge_card = render_card(post, "new", draft=huge_draft, draft_source="GigaChat")
    assert_valid_telegram_html(huge_card)
    assert "<code>" in huge_card and "</code>" in huge_card

    # Пустые бюджет и срок не выводятся
    minimal = dict(post, budget=None, deadline=None, contact_kind=None)
    min_card = render_card(minimal, "new")
    assert_valid_telegram_html(min_card)
    assert "💰" not in min_card and "⏳" not in min_card
    assert_valid_telegram_html(render_taken_message(post))


def test_all_menu_screens_valid_html():
    st = screens.start_text(49, 5, 2.0, new_owner=True, bots_only=False, llm_provider="gigachat")
    assert_valid_telegram_html(st, max_len=1024)
    assert "<b>📡 РАДАР ЗАКАЗОВ</b>" in st
    assert "<blockquote>" in st and "GigaChat" in st and "49" in st

    channels = [f"chan_{i}" for i in range(49)]
    rows = {f"chan_{i}": {"last_ok_at": "2026-12-22T01:00:00+00:00"} for i in range(45)}
    rows["chan_45"] = {"last_error": "timeout"}

    assert_valid_telegram_html(
        screens.status_text(
            last_cycle="2026-12-22T01:00:00+00:00",
            interval_min=5,
            mode="gigachat",
            channel_rows=rows,
            channels=channels,
            stats={"seen": 318, "matched": 12, "taken": 3, "snoozed": 2, "cancelled": 7},
            bots_only=False,
        )
    )
    assert_valid_telegram_html(screens.channels_text(channels, rows))
    assert_valid_telegram_html(screens.later_text([]))
    assert_valid_telegram_html(
        screens.later_text(
            [
                {
                    "id": 1,
                    "url": "https://t.me/x/1",
                    "text": "Нужен <бот> & API",
                    "snooze_until": "2026-12-22T12:00:00+00:00",
                }
            ]
        )
    )
    assert_valid_telegram_html(screens.help_text(2.0))


async def test_start_sends_cover_photo_and_fallbacks_cleanly(storage, cfg):
    radar = SimpleNamespace(
        channels=[f"c{i}" for i in range(49)],
        classifier=SimpleNamespace(mode="gigachat"),
        deliver_pending=AsyncMock(),
    )
    msg = SimpleNamespace(answer_photo=AsyncMock(), answer=AsyncMock())
    await cmd_start(msg, storage, radar, cfg, new_owner=False)
    msg.answer_photo.assert_awaited_once()
    kwargs = msg.answer_photo.await_args.kwargs
    assert isinstance(kwargs["photo"], FSInputFile)
    assert Path(kwargs["photo"].path).name == "cover.jpg"
    assert "<b>📡 РАДАР ЗАКАЗОВ</b>" in kwargs["caption"]
    assert "49" in kwargs["caption"]
    msg.answer.assert_not_awaited()

    # Fallback при отсутствии файла обложки
    msg_missing = SimpleNamespace(answer_photo=AsyncMock(), answer=AsyncMock())
    await _send_start(msg_missing, "<b>📡 РАДАР ЗАКАЗОВ</b>", None, cover_path=Path("/nonexistent/cover.jpg"))
    msg_missing.answer_photo.assert_not_awaited()
    msg_missing.answer.assert_awaited_once()

    # Fallback при ошибке отправки фото
    msg_err = SimpleNamespace(answer_photo=AsyncMock(side_effect=RuntimeError("network")), answer=AsyncMock())
    await _send_start(msg_err, "<b>📡 РАДАР ЗАКАЗОВ</b>", None)
    msg_err.answer_photo.assert_awaited_once()
    msg_err.answer.assert_awaited_once()


async def test_menu_callback_from_photo_message(storage, cfg):
    radar = SimpleNamespace(
        channels=["metaboxwork"],
        classifier=SimpleNamespace(mode="gigachat"),
    )
    # Нажатие переключателя на фото-сообщении редактирует подпись (edit_caption)
    photo_msg = SimpleNamespace(photo=[object()], edit_caption=AsyncMock(), edit_text=AsyncMock(), answer=AsyncMock())
    cb_toggle = SimpleNamespace(data="m:bots", answer=AsyncMock(), message=photo_msg)
    await cb_menu(cb_toggle, storage, radar, cfg)
    photo_msg.edit_caption.assert_awaited_once()
    photo_msg.edit_text.assert_not_awaited()

    # Переход в Статус с фото-сообщения отправляет текстовый экран (answer)
    photo_msg2 = SimpleNamespace(photo=[object()], edit_caption=AsyncMock(), edit_text=AsyncMock(), answer=AsyncMock())
    cb_status = SimpleNamespace(data="m:status", answer=AsyncMock(), message=photo_msg2)
    await cb_menu(cb_status, storage, radar, cfg)
    photo_msg2.answer.assert_awaited_once()
    photo_msg2.edit_text.assert_not_awaited()


def test_bot_commands_registered_list():
    cmds = {c.command: c.description for c in BOT_COMMANDS}
    assert {"start", "status", "channels", "later", "bots", "exchange", "help"} <= set(cmds)
    assert all(len(desc) >= 5 for desc in cmds.values())
