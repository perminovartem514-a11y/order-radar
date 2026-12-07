"""Разбор публичной веб-версии канала https://t.me/s/<channel>."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from selectolax.lexbor import LexborHTMLParser

from radar.models import ChannelPost

_CHANNEL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")


def normalize_channel(raw: str) -> str | None:
    """'@Name', 'https://t.me/name', 't.me/s/name' → 'name' (нижний регистр)."""
    s = raw.strip()
    if not s or s.startswith("#"):
        return None
    s = s.split()[0]
    s = re.sub(r"^https?://", "", s, flags=re.I)
    s = re.sub(r"^(t\.me|telegram\.me)/", "", s, flags=re.I)
    s = re.sub(r"^s/", "", s, flags=re.I)
    s = s.lstrip("@").split("/")[0].split("?")[0]
    if s.startswith("+") or not _CHANNEL_RE.match(s):
        return None
    return s.lower()


def _node_text(node) -> str:
    """Текст поста с сохранением переносов строк (<br>)."""
    parts: list[str] = []

    def walk(n):
        for child in n.iter(include_text=True):
            if child.tag == "-text":
                parts.append(child.text_content)
            elif child.tag == "br":
                parts.append("\n")
            elif child.tag in ("i",) and "emoji" in (child.attributes.get("class") or ""):
                parts.append(child.text(deep=True))
            else:
                walk(child)
                if child.tag in ("p", "blockquote", "pre"):
                    parts.append("\n")

    walk(node)
    text = "".join(parts).replace("\u200b", "").replace("\xa0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_channel_page(html: str, channel: str) -> tuple[list[ChannelPost], str | None]:
    """Возвращает (посты по возрастанию id, название канала)."""
    tree = LexborHTMLParser(html)
    title_node = tree.css_first(".tgme_channel_info_header_title") or tree.css_first('meta[property="og:title"]')
    title = None
    if title_node is not None:
        is_meta = title_node.tag == "meta"
        title = (title_node.attributes.get("content") if is_meta else title_node.text(deep=True)) or None
        title = title.strip() if title else None

    posts: list[ChannelPost] = []
    for msg in tree.css("div.tgme_widget_message[data-post]"):
        data_post = msg.attributes.get("data-post") or ""
        if "/" not in data_post:
            continue
        ch, _, pid = data_post.rpartition("/")
        if not pid.isdigit():
            continue
        # Текст: у постов с превью ссылки есть ещё .tgme_widget_message_link_preview — его не берём.
        text_nodes = [
            n
            for n in msg.css("div.tgme_widget_message_text")
            if "js-message_reply_text" not in (n.attributes.get("class") or "")
        ]
        text = _node_text(text_nodes[0]) if text_nodes else ""
        links: list[str] = []
        for a in msg.css("a.tgme_widget_message_inline_button[href]"):  # кнопки под постом («Открыть заказ»)
            href = (a.attributes.get("href") or "").strip()
            if href.startswith(("http://", "https://")) and href not in links:
                links.append(href)
        if text_nodes:
            for a in text_nodes[0].css("a[href]"):
                href = (a.attributes.get("href") or "").strip()
                if href.startswith(("http://", "https://", "mailto:", "tg://")) and href not in links:
                    links.append(href)
        time_node = msg.css_first("a.tgme_widget_message_date time[datetime]")
        posted_at = _parse_dt(time_node.attributes.get("datetime")) if time_node is not None else None
        has_media = bool(
            msg.css_first(
                ".tgme_widget_message_photo_wrap, .tgme_widget_message_video_player, "
                ".tgme_widget_message_document, .tgme_widget_message_voice"
            )
        )
        posts.append(
            ChannelPost(
                channel=(ch or channel).lower(),
                post_id=int(pid),
                text=text,
                posted_at=posted_at,
                url=f"https://t.me/{(ch or channel).lower()}/{pid}",
                channel_title=title,
                has_media=has_media,
                links=links[:20],
            )
        )
    posts.sort(key=lambda p: p.post_id)
    return posts, title


def page_is_channel_preview(html: str) -> bool:
    """True, если это именно веб-лента канала (а не страница «Contact @x» / приватный канал)."""
    return "tgme_channel_history" in html
