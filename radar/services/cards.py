"""Сборка текстов карточек и извлечение контактов. Чистые функции, без Telegram."""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from radar.services.buckets import BUCKET_B
from radar.services.prefilter import strip_channel_footer
from radar.storage.db import parse_iso
from radar.texts import ru

MSK = ZoneInfo("Europe/Moscow")
TITLE_MAX = 90
SUMMARY_MAX = 280
_HASHTAG_LINE = re.compile(r"^(\s*#[\wа-яё_]+\s*)+$", re.I)
_SERVICE_LINE = re.compile(r"^\s*(💰|⏳|🗂|📈|контакт|контакты|бюджет|срок|хештеги|id:)", re.I)
_SKIP_HOSTS = ("t.me/addlist", "t.me/+", "t.me/joinchat", "telegram.org", "?q=%23")


def esc(s: str | None) -> str:
    return html.escape(s or "", quote=False)


def category_icon(category: str | None) -> str:
    """Подбирает аккуратный значок под категорию заказа."""
    low = (category or "").lower()
    if any(k in low for k in ("бот", "mini app", "telegram")):
        return "🤖"
    if any(k in low for k in ("автоматиз", "скрипт", "парсер", "интеграц", "n8n", "make")):
        return "⚡"
    if any(k in low for k in ("нейросет", "ии-агент", "llm", "gpt", "ai")):
        return "🧠"
    if any(k in low for k in ("видео", "монтаж", "reels", "shorts", "моушн", "анимац")):
        return "🎬"
    if any(k in low for k in ("музык", "звук", "озвуч", "аудио", "саунд", "бит")):
        return "🎵"
    if any(k in low for k in ("дизайн", "карточк", "картин", "логотип", "баннер", "figma", "презентац")):
        return "🎨"
    if any(k in low for k in ("текст", "сценари", "копирайт", "стать", "редактур")):
        return "✍️"
    if any(k in low for k in ("smm", "смм", "креатив", "таргет", "реклам")):
        return "📱"
    if any(k in low for k in ("сайт", "лендинг", "вёрстк", "верстк", "tilda", "веб")):
        return "🌐"
    return "✨"


def fmt_msk(dt: datetime | None, with_date: bool = True) -> str:
    if not dt:
        return "время неизвестно"
    local = dt.astimezone(MSK)
    today = datetime.now(MSK).date()
    if not with_date or local.date() == today:
        return local.strftime("%H:%M МСК")
    return local.strftime("%d.%m, %H:%M МСК")


def _clean_lines(text: str) -> list[str]:
    body = strip_channel_footer(text or "")
    out = []
    for line in body.splitlines():
        line = line.strip(" \t•—-*")
        if not line or _HASHTAG_LINE.match(line):
            continue
        line = re.sub(r"(#[\wа-яё_]+\s*)+$", "", line, flags=re.I).strip()
        if line:
            out.append(line)
    return out


def _cut(s: str, n: int) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= n:
        return s
    cut = s[: n - 1].rsplit(" ", 1)[0]
    return cut.rstrip(",.;:—- ") + "…"


def make_title(text: str) -> str:
    for line in _clean_lines(text):
        t = re.sub(r"^[^\wа-яё«\"(]+", "", line, flags=re.I)  # убрать эмодзи в начале
        t = re.sub(r"^объявление\s*", "", t, flags=re.I)
        if re.fullmatch(r"(есть работа|я специалист|вакансия|заказ)\W*", t.strip(), flags=re.I):
            continue  # служебная шапка канала (metaboxwork) — берём следующую строку
        if len(t) >= 4:
            return _cut(t, TITLE_MAX)
    return "Заказ без заголовка"


def make_summary(text: str) -> str:
    lines = _clean_lines(text)
    body = [ln for ln in lines[1:] if not _SERVICE_LINE.match(ln)]
    if not body:
        body = lines[:1]
    return _cut(" ".join(body), SUMMARY_MAX)


def contact_line(post: dict[str, Any]) -> str | None:
    """Строка про контакт для блока метаданных карточки (HTML) или None для старых постов."""
    kind = post.get("contact_kind")
    if kind == "direct":
        return ru.CARD_DIRECT.format(contact=esc(post.get("contact")))
    if kind == "other":
        return ru.CARD_OTHER.format(contact=esc(post.get("contact")))
    if kind == "exchange":
        return ru.CARD_EXCHANGE.format(source=esc(post.get("contact_source") or "биржу"))
    if kind == "none":
        return ru.CARD_NO_CONTACT
    return None


def is_direct(post: dict[str, Any]) -> bool:
    return post.get("contact_kind") in ("direct", "other")


def render_card(
    post: dict[str, Any],
    state: str = "new",
    until: datetime | None = None,
    *,
    draft: str | None = None,
    draft_source: str | None = None,
) -> str:
    """Собирает стильную HTML-карточку заказа. state: new | remind | snoozed | taken | skipped."""
    title = make_title(post["text"])
    url = post["url"]
    if state == "skipped":
        return ru.CARD_SKIPPED.format(title=esc(title), url=esc(url))

    raw_category = post.get("category") or "Быстрый заказ"
    category = esc(raw_category)
    icon = category_icon(raw_category)

    if state == "new" and post.get("bucket") == BUCKET_B:
        header = ru.CARD_HEADER_BUCKET_B.format(icon=icon, category=category)
    else:
        header = {
            "new": ru.CARD_HEADER_NEW,
            "remind": ru.CARD_HEADER_REMIND,
            "taken": ru.CARD_HEADER_TAKEN,
            "snoozed": ru.CARD_HEADER_SNOOZED,
        }[state].format(icon=icon, category=category, until=fmt_msk(until, with_date=False))

    meta: list[str] = []
    if post.get("budget"):
        meta.append(ru.CARD_BUDGET.format(budget=esc(_cut(post["budget"], 60))))
    if post.get("deadline"):
        deadline = re.sub(r"^(срок\w*|дедлайн)\s*:?\s*", "", post["deadline"], flags=re.I)
        if deadline.strip():
            meta.append(ru.CARD_DEADLINE.format(deadline=esc(_cut(deadline, 60))))
    meta.append(
        ru.CARD_SOURCE.format(
            url=esc(url),
            channel=esc(post["channel"]),
            posted=fmt_msk(parse_iso(post.get("posted_at"))),
        )
    )
    cl = contact_line(post)
    if cl:
        meta.append(cl)

    meta_block = "<blockquote>" + "\n".join(meta) + "</blockquote>"

    parts: list[str] = [header, f"<b>{esc(title)}</b>", "", meta_block]

    summary = post.get("summary") or make_summary(post["text"])
    if summary and summary != title:
        parts += ["", esc(_cut(summary, SUMMARY_MAX))]

    text_out = "\n".join(parts)

    if draft and state in ("new", "remind", "snoozed"):
        # Строгий расчёт длины: никогда не режем HTML внутри тега <code> и не выходим за 4096 символов
        wrapper_len = len(ru.CARD_DRAFT_BLOCK.format(draft=""))
        budget_chars = 4000 - len(text_out) - 2 - wrapper_len
        if budget_chars >= 40:
            raw_draft = draft.strip()
            safe_draft = esc(raw_draft)
            while len(safe_draft) > budget_chars and raw_draft:
                raw_draft = raw_draft[: max(0, len(raw_draft) - 20)].rstrip()
                safe_draft = esc(raw_draft + "…") if raw_draft else ""
            if safe_draft:
                block = ru.CARD_DRAFT_BLOCK.format(draft=safe_draft)
                if len(text_out) + 2 + len(block) <= 4096:
                    text_out = f"{text_out}\n\n{block}"

    return text_out


_USER_RE = re.compile(r"(?<![\w@/.])@([A-Za-z][A-Za-z0-9_]{3,31})\b")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(?:\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}")


def extract_contacts(post: dict[str, Any]) -> list[str]:
    """Контакты заказчика из текста поста (без рекламного хвоста канала). Возвращает HTML-строки."""
    body = strip_channel_footer(post.get("text") or "")
    channel = (post.get("channel") or "").lower()
    items: list[str] = []
    seen: set[str] = set()

    def add(key: str, html_item: str) -> None:
        if key not in seen:
            seen.add(key)
            items.append(html_item)

    for email in _EMAIL_RE.findall(body):
        add(email.lower(), f"✉️ {esc(email)}")
    body_wo_email = _EMAIL_RE.sub(" ", body)
    for u in _USER_RE.findall(body_wo_email):
        if u.lower() == channel:
            continue
        add(u.lower(), f"💬 @{esc(u)}")
    for ph in _PHONE_RE.findall(body):
        add(re.sub(r"\D", "", ph), f"📞 {esc(ph.strip())}")
    try:
        links = json.loads(post.get("links") or "[]")
    except (TypeError, ValueError):
        links = []
    has_order_link = any("startapp=" in x for x in links)
    for link in links:
        low = link.lower()
        if has_order_link and "?start=" in low:
            continue  # общий вход в бот канала не нужен, есть прямая ссылка на заказ
        if any(h in low for h in _SKIP_HOSTS) or low.rstrip("/").endswith(f"t.me/{channel}"):
            continue
        m = re.match(r"https?://t\.me/([A-Za-z0-9_]{4,32})(?:[/?].*)?$", link)
        if m and m.group(1).lower() in seen:
            continue
        if "startapp=" in low:
            label = "🔗 Открыть заказ"
        elif re.search(r"t\.me/\w*bot\b", low):
            label = "🤖 Отклик через бота"
        else:
            label = "🔗 Ссылка"
        add(low, f'{label}: <a href="{esc(link)}">{esc(_cut(link.split("://", 1)[-1], 40))}</a>')
    return items[:6]


def render_taken_message(post: dict[str, Any]) -> str:
    contacts = extract_contacts(post)
    block = ru.TAKEN_CONTACTS.format(items="\n".join(contacts)) if contacts else ru.TAKEN_NO_CONTACTS
    return ru.TAKEN_MESSAGE.format(
        title=esc(make_title(post["text"])), contacts=block, url=esc(post["url"]), channel=esc(post["channel"])
    )
