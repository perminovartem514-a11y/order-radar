"""Детектор заказов на разработку Telegram-ботов и mini apps.

В режиме «только боты» отсекает дизайн, монтаж, тексты и чужие мессенджеры,
но пропускает типичные формулировки: тг-бот, чат-бот, бот для записи,
автоворонка в ТГ, aiogram, telebot, mini app.
"""

from __future__ import annotations

import re

from radar.services.prefilter import strip_channel_footer

# «бот» как отдельное слово, не кусок «работа» / «разработка» / «доработка».
_BOT_RU = r"(?<![а-яёa-z])бот(?:ах|ами|ам|ов|ом|ы|а|у|е)?(?![а-яёa-z])"
_BOT_EN = r"\bbots?\b"
_BOT = rf"(?:{_BOT_RU}|{_BOT_EN})"

_TG = (
    r"(?:телеграм[а-яё]*|telegram|(?<![а-яёa-z])тг(?![а-яёa-z])|(?<![a-z])tg(?![a-z])|"
    r"aiogram|telebot|botfather|pytelegram|python-telegram-bot|gramm[yу])"
)

_OTHER_IM = r"(?:whats?app|ватсап|вацап|viber|вайбер|discord|дискорд|вконтакте)"
# «в MAX» / «чат-бот в Макс», но не «максимум» и не «max_tokens».
_OTHER_MAX = r"(?<![а-яёa-z])(?:max|макс)(?![а-яёa-z])"
_OTHER = rf"(?:{_OTHER_IM}|{_OTHER_MAX})"

_STRONG = [
    rf"телеграм[а-яё]*[- ]?(?:{_BOT}|bot)",
    rf"telegram[- ]?(?:{_BOT}|bots?)",
    rf"(?<![а-яёa-z])тг[- ]?{_BOT}",
    r"(?<![a-z])tg[- ]?bots?",
    rf"чат[- ]?{_BOT}",
    r"chat[- ]?bots?",
    r"мини[- ]?апп(?:а|у|ом|е|ы|ов)?",
    rf"мини[- ]?приложен\w{{0,8}}.{{0,40}}{_TG}",
    rf"{_TG}.{{0,40}}мини[- ]?приложен",
    r"mini[- ]?apps?",
    r"telegram[- ]?mini",
    r"\baiogram\b",
    r"\btelebot\b",
    r"pytelegram",
    r"python-telegram-bot",
    r"\bbotfather\b",
    r"\bgramm[yу]\b",
    rf"автоворонк\w{{0,8}}.{{0,80}}(?:{_TG}|{_BOT})",
    rf"(?:{_TG}).{{0,80}}автоворонк",
    rf"воронк\w{{0,8}}\s+(?:продаж\s+)?(?:в|для)\s+{_TG}",
    rf"{_BOT}\s+для\s+записи",
]

_DEV_VERB = (
    r"(?:разработать|разработки|разработка|создать|создания|создание|написать|написание|"
    r"сделать|доработать|доработки|доработка|запилить|напилить|запустить|починить|"
    r"исправить|поднять|настроить|настройки|настройка|собрать)"
)

_ORDER_WORD = r"(?:нужен|нужна|нужно|надо|ищу|ищем|ищет|ищут|требуется|требуются|необходим[аое]?|заказ)"

_DEV_NEAR_BOT = [
    rf"{_DEV_VERB}\w*\s+.{{0,40}}{_BOT}",
    rf"{_BOT}\s+.{{0,20}}{_DEV_VERB}",
    rf"{_ORDER_WORD}\s+.{{0,50}}{_BOT}",
    rf"{_ORDER_WORD}\s+.{{0,40}}(?:разработчик[аеу]?|программист[аеу]?|ботмейкер[аеу]?)"
    rf"\s+.{{0,30}}(?:{_BOT}|{_TG}|aiogram)",
    rf"{_ORDER_WORD}\s+.{{0,30}}{_TG}.{{0,20}}(?:{_BOT}|разработ)",
]

# Не разработка бота: логотип, тексты, оператор, торговый робот без ТГ.
_NOT_DEV = [
    rf"логотип.{{0,50}}(?:{_BOT}|{_TG})",
    rf"(?:{_BOT}|{_TG}).{{0,40}}логотип",
    rf"аватарк?\w*.{{0,40}}{_BOT}",
    rf"обложк\w*.{{0,40}}(?:для\s+)?(?:{_TG}|{_BOT})",
    rf"(?:копирайт|тексты?\s+для|сценари\w*\s+для)\s+(?:{_TG}[- ]?)?{_BOT}",
    r"ui/?ux.{0,30}mini[- ]?app",
    r"дизайн(?:а|е|у)?\s+(?:для\s+)?(?:телеграм|telegram|мини[- ]?апп|mini[- ]?app)",
    rf"оператор[аы]?\s+(?:чат[- ]?)?{_BOT}",
    rf"веден\w+\s+(?:чат[- ]?)?{_BOT}",
    r"(?:mev[- ]?bot|торговый бот|trading bot|арбитражн\w+\s+бот)",
    r"детект(?:у|а|ом)?\s+ботов",
    r"selenium.{0,40}бот",
]


def _search_any(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        m = re.search(p, text, flags=re.I)
        if m:
            return m.group(0).strip()
    return None


def is_telegram_bot_order(text: str) -> tuple[bool, str]:
    """True, если пост — заказ на разработку Telegram-бота или mini app."""
    body = strip_channel_footer((text or "").strip())
    if len(body) < 20:
        return False, "слишком короткий текст"

    not_dev = _search_any(_NOT_DEV, body)
    # «нужен логотип для бота» тоже заказ по форме, но не разработка — глагол разработки обязателен.
    clearly_dev = _search_any(
        [rf"{_DEV_VERB}\w*\s+.{{0,40}}{_BOT}", rf"{_BOT}\s+.{{0,20}}{_DEV_VERB}"],
        body,
    )
    if not_dev and not clearly_dev:
        return False, f"не разработка бота: {not_dev}"

    other = re.search(_OTHER, body, flags=re.I)
    tg = re.search(_TG, body, flags=re.I)
    if other and not tg:
        if re.search(rf"(?:{_BOT}|чат).{{0,30}}{_OTHER}|{_OTHER}.{{0,30}}{_BOT}", body, flags=re.I):
            return False, "бот не для Telegram"

    hit = _search_any(_STRONG, body) or _search_any(_DEV_NEAR_BOT, body)
    if not hit:
        return False, "не заказ на Telegram-бота"
    return True, f"заказ на Telegram-бота: {hit}"


def bots_only_enabled(value: str | None) -> bool:
    """Режим «только боты»: включён по умолчанию (нет настройки или значение не «0»)."""
    return value != "0"


def is_soft_prefilter_fail(reason: str) -> bool:
    """Ошибки предфильтра, которые можно обойти, если это явно заказ на бота."""
    return reason.startswith(
        (
            "тема не для агента",
            "нет темы, которую делает агент",
            "нет признаков заказа",
        )
    )


# В каналах про ботов слово «вакансия» часто значит разовый заказ.
# В режиме «только боты» режем только явный найм в штат / долгую занятость.
BOTS_ONLY_VACANCY_PATTERNS = [
    r"в штат\b",
    r"штатн\w+ (основ|форм|работ|сотрудник)",
    r"полная занятость",
    r"full[- ]?time",
    r"на постоянную (основу|работу)",
    r"постоянная работа",
    r"фултайм",
    r"\bв офис[е]?\b",
    r"гибридный формат",
    r"оформлени[ея] по тк",
    r"\bоклад\b",
    r"собеседовани",
    r"заработная плата",
    r"на постоянку",
    r"part[- ]?time",
    r"регулярн\w* сопровожд",
    r"опыт(?:а)? работы от\s*\d",
    r"для отклика:",
    r"в команду требу",
    r"qa[- ]?инженер",
    r"\bqa engineer\b",
]
