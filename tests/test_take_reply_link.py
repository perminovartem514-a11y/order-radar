"""«✅ Взять» открывает чат клиента с подставленным откликом (черновик в поле ввода)."""

from __future__ import annotations

import html
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import pytest

from radar.handlers.cards import cb_card, cb_draft
from radar.keyboards import inline
from radar.services.cards import render_card
from radar.services.drafts import template_draft
from radar.services.reply_link import MAX_BUTTON_URL_LEN, direct_username, reply_chat_url
from radar.texts import ru
from tests.conftest import make_post

DRAFT = "Привет! Я Артём, делаю Telegram-ботов.\nПодскажи детали & сроки? 100% сделаю 🚀\nАртём"


def _post(**kw):
    base = {
        "id": 5,
        "channel": "testchan",
        "text": "Нужен Telegram-бот. Контакт: @coffee_owner",
        "url": "https://t.me/testchan/5",
        "links": "[]",
        "status": "sent",
        "contact_kind": "direct",
        "contact": "@coffee_owner",
        "contact_url": "https://t.me/coffee_owner",
        "draft_text": DRAFT,
        "bucket": "A",
    }
    base.update(kw)
    return base


def _buttons(kb):
    return [b for row in kb.inline_keyboard for b in row]


def _take(kb):
    return next(b for b in _buttons(kb) if b.text == ru.BTN_TAKE)


def _decoded(url: str) -> str:
    return parse_qs(urlsplit(url).query, keep_blank_values=True)["text"][0]


def test_direct_contact_take_is_chat_link_with_draft():
    kb = inline.card(5, "https://t.me/testchan/5", post=_post())
    take = _take(kb)
    assert take.callback_data is None
    assert take.url.startswith("https://t.me/coffee_owner?text=")
    assert _decoded(take.url) == DRAFT  # тот же текст, что показан в карточке
    assert "%20" in take.url or "+" not in take.url
    # ссылка не сообщает боту о нажатии — рядом есть «☑️ Взял»
    row = next(r for r in kb.inline_keyboard if take in r)
    assert [b.text for b in row] == [ru.BTN_TAKE, ru.BTN_MARK_TAKEN, ru.BTN_SNOOZE, ru.BTN_SKIP]
    assert row[1].callback_data == "t:5"
    # верхняя «✅ Да — открыть чат» тоже подставляет отклик
    assert kb.inline_keyboard[0][0].url == take.url


def test_card_text_contains_same_draft():
    post = _post()
    card_html = render_card(post, "new", draft=post["draft_text"])
    shown = _decoded(_take(inline.card(5, post["url"], post=post)).url)
    assert html.escape(shown, quote=False) in card_html


NONE_ROW = [ru.BTN_TAKE, ru.BTN_SNOOZE, ru.BTN_SKIP]


@pytest.mark.parametrize(
    "kw",
    [
        {"contact_kind": "exchange", "contact": None, "contact_url": None, "contact_source": "Kwork"},
        {"contact_kind": "none", "contact": None, "contact_url": None},
        {"contact_kind": "other", "contact": "+7 999 123-45-67", "contact_url": None},
        {"contact_kind": None, "contact": None, "contact_url": None},  # старый пост без разметки
        {"draft_text": None},  # карточка, отправленная до обновления: отклик не сохранён
        {"draft_text": "   "},
        {"contact_url": "https://t.me/some_channel_bot", "contact": "@some_channel_bot"},
        {"contact_url": "https://t.me/coffee_owner/12", "contact": None},  # ссылка на пост, не на человека
        {"contact_url": "https://t.me/+AbCdEf", "contact": None},
    ],
)
def test_fallback_keeps_old_take_button(kw):
    kb = inline.card(5, "https://t.me/testchan/5", post=_post(**kw))
    take = _take(kb)
    assert take.url is None and take.callback_data == "t:5"
    assert not any(b.text == ru.BTN_MARK_TAKEN for b in _buttons(kb))
    assert [b.text for b in kb.inline_keyboard[1]] == NONE_ROW


def test_no_post_keeps_old_behavior():
    kb = inline.card(5, "https://t.me/testchan/5")
    assert _take(kb).callback_data == "t:5"


def test_too_long_url_falls_back_without_truncation():
    long_draft = "Привет! " + "Очень длинный отклик. " * 40
    assert len(reply_chat_url(_post(), long_draft) or "") == 0
    kb = inline.card(5, "https://t.me/testchan/5", post=_post(draft_text=long_draft))
    assert _take(kb).callback_data == "t:5"
    assert kb.inline_keyboard[0][0].url == "https://t.me/coffee_owner"  # чат открывается без текста


def test_url_length_boundary():
    post = _post()
    base = len("https://t.me/coffee_owner?text=")
    fits = "a" * (MAX_BUTTON_URL_LEN - base)
    url = reply_chat_url(post, fits)
    assert url is not None and len(url) == MAX_BUTTON_URL_LEN
    assert reply_chat_url(post, fits + "a") is None
    # кириллица: одна буква = 6 символов в URL
    cyr = "я" * ((MAX_BUTTON_URL_LEN - base) // 6)
    assert reply_chat_url(post, cyr) is not None
    assert reply_chat_url(post, cyr + "я") is None


def test_special_characters_roundtrip():
    text = "A+B & C=D? #1 100% @ник\nстрока 2"
    url = reply_chat_url(_post(), text)
    assert "+" not in url.split("?text=")[1] and "&" not in url and "#" not in url
    assert _decoded(url) == text
    assert _decoded(reply_chat_url(_post(), "@nick привет")) == " @nick привет"


def test_username_from_contact_field():
    assert direct_username(_post(contact_url="https://t.me/coffee_owner")) == "coffee_owner"
    assert direct_username({"contact_kind": "direct", "contact": "@coffee_owner"}) == "coffee_owner"


def test_snoozed_card_keeps_link():
    kb = inline.card(5, "https://t.me/testchan/5", snoozed=True, post=_post(status="snoozed"))
    assert _take(kb).url
    row = next(r for r in kb.inline_keyboard if _take(kb) in r)
    assert [b.text for b in row] == [ru.BTN_TAKE, ru.BTN_MARK_TAKEN, ru.BTN_SKIP]


def fake_callback(data: str):
    msg = SimpleNamespace(
        edit_text=AsyncMock(), answer=AsyncMock(return_value=SimpleNamespace(chat=SimpleNamespace(id=1), message_id=77))
    )
    return SimpleNamespace(data=data, answer=AsyncMock(), message=msg)


async def _sent(storage, **kw):
    rid = await storage.insert_post_if_new(make_post(**kw))
    await storage.set_status(rid, "sent")
    await storage.save_contact(rid, "direct", "@coffee_owner", "https://t.me/coffee_owner", None)
    return rid


async def test_draft_is_persisted_and_migration_adds_column(storage):
    rid = await _sent(storage)
    assert (await storage.get_post(rid))["draft_text"] is None
    await storage.save_draft(rid, DRAFT)
    assert (await storage.get_post(rid))["draft_text"] == DRAFT


async def test_other_reply_updates_card_and_link(storage, monkeypatch):
    rid = await _sent(storage)
    await storage.save_draft(rid, "Старый отклик, который был в карточке раньше.")
    new_text = "Новый отклик от GigaChat: привет! Готов сделать бота, напишите детали задачи."

    async def fake_make_draft(post, llm, timeout=25.0):
        return new_text, "GigaChat"

    monkeypatch.setattr("radar.services.drafts.make_draft", fake_make_draft)
    cb = fake_callback(f"d:{rid}")
    await cb_draft(cb, storage, SimpleNamespace(classifier=SimpleNamespace(llm=None)))
    assert (await storage.get_post(rid))["draft_text"] == new_text
    edited_text = cb.message.edit_text.await_args.args[0]
    assert html.escape(new_text, quote=False) in edited_text and "Старый отклик" not in edited_text
    kb = cb.message.edit_text.await_args.kwargs["reply_markup"]
    assert _decoded(_take(kb).url) == new_text
    cb.message.answer.assert_not_awaited()  # без лишнего отдельного сообщения


async def test_mark_taken_still_works_for_link_cards(storage, cfg):
    rid = await _sent(storage)
    await storage.save_draft(rid, DRAFT)
    cb = fake_callback(f"t:{rid}")
    await cb_card(cb, storage, cfg)
    assert (await storage.get_post(rid))["status"] == "taken"
    kb = cb.message.edit_text.await_args.kwargs["reply_markup"]
    assert _decoded(kb.inline_keyboard[0][0].url) == DRAFT  # после отметки чат тоже с откликом


SEED = Path(__file__).resolve().parent.parent / "seed" / "radar.db"


def test_seed_contacts_links():
    if not SEED.exists():
        pytest.skip("нет seed/radar.db")
    c = sqlite3.connect(f"file:{SEED}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    rows = [dict(r) for r in c.execute("SELECT * FROM posts WHERE contact_kind IS NOT NULL")]
    c.close()
    linked = fallback = too_long = 0
    for r in rows:
        r["draft_text"] = template_draft(r)
        kb = inline.card(r["id"], r["url"], post=r)
        take = _take(kb)
        if r["contact_kind"] == "direct" and direct_username(r):
            url = reply_chat_url(r, r["draft_text"])
            if url is None:
                too_long += 1
                assert take.callback_data == f"t:{r['id']}"
            else:
                linked += 1
                assert take.url == url and len(url) <= MAX_BUTTON_URL_LEN
                assert _decoded(url) == r["draft_text"].strip()
        else:
            fallback += 1
            assert take.callback_data == f"t:{r['id']}"
    assert linked > 0 and fallback > 0
