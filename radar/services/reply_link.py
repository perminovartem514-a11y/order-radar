"""Ссылка «открыть чат с клиентом и подставить отклик» для кнопки «✅ Взять».

https://t.me/<username>?text=<отклик> открывает личный чат с пользователем и кладёт текст
в поле ввода как черновик. Сообщение само не отправляется — его отправляет человек.
Чистые функции, без Telegram и БД.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

# Telegram не публикует лимит длины URL кнопки. 2048 — осторожный потолок (как у браузеров).
# Если ссылка длиннее, текст НЕ обрезаем: кнопка остаётся прежней callback-кнопкой «✅ Взять».
MAX_BUTTON_URL_LEN = 2048

_USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")
_CONTACT_URL_RE = re.compile(r"^https?://(?:t\.me|telegram\.me)/(?:@)?([A-Za-z][A-Za-z0-9_]{3,31})/?$", re.I)


def direct_username(post: dict[str, Any] | None) -> str | None:
    """Username живого человека из прямого контакта или None (биржа, бот, телефон, только пост)."""
    if not post or post.get("contact_kind") != "direct":
        return None
    name: str | None = None
    m = _CONTACT_URL_RE.match((post.get("contact_url") or "").strip())
    if m:
        name = m.group(1)
    else:
        contact = (post.get("contact") or "").strip()
        if contact.startswith("@") and _USERNAME_RE.match(contact[1:]):
            name = contact[1:]
    if not name or name.lower().endswith("bot"):
        return None
    return name


def reply_chat_url(post: dict[str, Any] | None, draft: str | None) -> str | None:
    """Ссылка на чат с подставленным откликом или None, если так открыть чат нельзя."""
    name = direct_username(post)
    text = (draft or "").strip()
    if not name or not text:
        return None
    if text.startswith("@"):
        text = " " + text  # иначе Telegram примет текст за inline-запрос
    url = f"https://t.me/{name}?text={quote(text, safe='')}"
    if len(url) > MAX_BUTTON_URL_LEN:
        return None
    return url
