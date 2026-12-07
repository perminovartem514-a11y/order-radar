"""Определение прямого контакта заказчика в посте. Чистые функции, без Telegram и БД.

kind:
  direct   — в посте @username или t.me/username живого человека: можно написать сразу
  other    — только телефон или e-mail
  exchange — отклик через биржу, форму или бота (freelance.tg/Profi, Kwork, hh.ru, чужой бот…)
  none     — контакта в посте нет
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from radar.services.prefilter import strip_channel_footer

# Не люди: сервисные имена Telegram и рекламные/служебные аккаунты каналов, замеченные в реальных постах.
STATIC_EXCLUDE = frozenset(
    {
        "telegram", "durov", "username", "gmail", "mail", "bot", "botfather", "channel", "admin",
        "no_scam_warn", "mrremoter", "freelance_barmen", "freelance_rabota_chat", "neirofreelance",
        "freelance_tgbot",
    }
)  # fmt: skip
_RESERVED_PATHS = frozenset(
    {"addlist", "joinchat", "share", "proxy", "socks", "iv", "s", "c", "boost", "login", "setlanguage", "addstickers"}
)
BOILERPLATE_MIN_POSTS = 4  # имя в ≥4 постах одного канала — это реклама/подпись канала, а не заказчик

_AT_RE = re.compile(r"(?<![\w@/.])@([A-Za-z][A-Za-z0-9_]{4,31})\b")
_TME_RE = re.compile(
    r"(?:https?://)?(?:t(?:elegram)?\.me|telegram\.dog)/([A-Za-z][A-Za-z0-9_]{4,31})(/[^\s]*)?(?=$|[\s,.;)»\"'<])",
    re.I,
)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(?:\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}")

# (подстрока в ссылке → название источника)
_EXCHANGE_HOSTS = [
    ("freelance_tgbot", "freelance.tg (Profi)"),
    ("profi.ru", "Profi.ru"),
    ("kwork.ru", "Kwork"),
    ("jobss.ru", "jobss.ru"),
    ("fl.ru", "FL.ru"),
    ("hh.ru", "hh.ru"),
    ("habr.com", "Хабр Фриланс"),
    ("youdo.com", "YouDo"),
    ("workzilla", "Workzilla"),
    ("vseti.app", "vseti.app"),
    ("forms.gle", "форма"),
    ("docs.google.com/forms", "форма"),
    ("pro-talk.ru", "pro-talk.ru"),
]
FREELANCETG_CHANNELS_PREFIX = "freelancetg_"
# Источники, где откликнуться можно бесплатно. Всё остальное «через биржу» (freelance.tg/Profi, Kwork, FL.ru,
# YouDo, чужие боты…) — платный отклик или релей с задержкой: такие заказы не показываем.
FREE_EXCHANGE_SOURCES = frozenset({"форма", "hh.ru"})


def is_paywalled(kind: str | None, source: str | None) -> bool:
    return kind == "exchange" and source not in FREE_EXCHANGE_SOURCES


@dataclass(frozen=True, slots=True)
class Contact:
    kind: str  # direct | other | exchange | none
    contact: str | None = None  # "@user", телефон или e-mail
    url: str | None = None  # https://t.me/user — для кнопки «Написать»
    source: str | None = None  # для exchange: «Kwork», «freelance.tg (Profi)»…


def _is_person(name: str, exclude: frozenset[str]) -> bool:
    low = name.lower()
    if low in STATIC_EXCLUDE or low in exclude or low in _RESERVED_PATHS:
        return False
    return not low.endswith("bot")  # боты: …_bot, …Bot


def _links(links: str | Iterable[str] | None) -> list[str]:
    if links is None:
        return []
    if isinstance(links, str):
        try:
            links = json.loads(links or "[]")
        except ValueError:
            return []
    return [x for x in links if isinstance(x, str)]


def candidate_names(text: str, links: str | Iterable[str] | None) -> list[str]:
    """Все @имена и t.me/имена из текста и ссылок (без фильтров), по порядку, без повторов."""
    out: list[str] = []
    for m in _AT_RE.finditer(_EMAIL_RE.sub(" ", text or "")):
        out.append(m.group(1))
    for src in [text or "", *_links(links)]:
        for m in _TME_RE.finditer(src):
            if m.group(2) and re.match(r"/\d+", m.group(2)):  # t.me/chan/123 — ссылка на пост, не на человека
                continue
            out.append(m.group(1))
    seen: set[str] = set()
    uniq = []
    for n in out:
        if n.lower() not in seen:
            seen.add(n.lower())
            uniq.append(n)
    return uniq


def boilerplate_names(posts: Iterable[tuple[str, str | Iterable[str] | None]]) -> frozenset[str]:
    """Имена, которые повторяются в ≥ BOILERPLATE_MIN_POSTS постах канала (подписи, реклама)."""
    cnt: Counter[str] = Counter()
    for text, links in posts:
        for n in {x.lower() for x in candidate_names(text, links)}:
            cnt[n] += 1
    return frozenset(n for n, c in cnt.items() if c >= BOILERPLATE_MIN_POSTS)


def detect_contact(
    text: str,
    links: str | Iterable[str] | None,
    channel: str,
    *,
    boilerplate: frozenset[str] = frozenset(),
    channels: Iterable[str] = (),
) -> Contact:
    ch = (channel or "").lower()
    exclude = frozenset({ch, *(c.lower() for c in channels)}) | boilerplate
    body = strip_channel_footer(text or "")
    footer = (text or "")[len(body) :] if (text or "").startswith(body) else ""
    footer_low = footer.lower()
    link_list = _links(links)

    # 1) живой человек в Telegram: сначала тело поста, потом ссылки (гиперссылка «Написать»)
    for name in candidate_names(body, []):
        if _is_person(name, exclude):
            return Contact("direct", f"@{name}", f"https://t.me/{name}")
    for name in candidate_names("", link_list):
        if _is_person(name, exclude) and name.lower() not in footer_low:
            return Contact("direct", f"@{name}", f"https://t.me/{name}")

    # 2) биржа / форма / бот
    low_links = [x.lower() for x in link_list]
    for needle, label in _EXCHANGE_HOSTS:
        if any(needle in x for x in low_links):
            return Contact("exchange", source=label)
    if ch.startswith(FREELANCETG_CHANNELS_PREFIX):
        return Contact("exchange", source="freelance.tg (Profi)")
    if any(re.search(r"t\.me/[\w]*bot(?:[/?]|$)", x) for x in low_links):
        return Contact("exchange", source="бот")

    # 3) телефон / e-mail
    emails = _EMAIL_RE.findall(body)
    if emails:
        return Contact("other", emails[0])
    phones = _PHONE_RE.findall(body)
    if phones:
        return Contact("other", phones[0].strip())
    return Contact("none")
