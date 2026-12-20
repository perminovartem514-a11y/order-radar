"""Фильтр «только IT-разработка» (с 20.12.2026, по просьбе Тёмы).

Пропускает только заказы, где нужно что-то разработать или настроить в IT:
Telegram-боты / mini apps / чат-боты / автоворонки, сайты / лендинги / веб-приложения / магазины,
CRM / админки / личные кабинеты, скрипты / парсеры / автоматизации / интеграции,
интеграции с ИИ и ИИ-агенты (разработка, а не генерация картинок/видео),
доработка и фикс кода, вёрстка, фронтенд/бэкенд, мобильные приложения.

Отсекает дизайн, видео/монтаж/Reels/ИИ-контент, тексты, SMM/маркетинг/продажи,
вакансии в штат, резюме и саморекламу исполнителей.
"""

from __future__ import annotations

import re

from radar.services.prefilter import _find, strip_channel_footer

NB = r"(?<![а-яёa-z])"   # перед словом не буква
NA = r"(?![а-яёa-z])"    # после слова не буква
BOT = NB + r"бот(?:а|у|ом|е|ы|ов|ам|ами)?(?![а-яё])"

# --- Шапка поста (роль/тема, которую ищут) ---
ROLE_NON_DEV = [
    r"дизайн", r"\bdesigner", r"иллюстратор", r"illustrator", r"художник", r"ретуш", r"\bui\b", r"\bux\b",
    r"монтаж", r"рилс", r"reels", r"видеомейкер", r"видеограф", r"креатор", r"мультипликатор", r"artist", r"арт",
    r"аниматор", r"motion", r"моушн", r"озвучк", r"диктор",
    r"копирайтер", r"\bавтор", r"редактор", r"сценарист", r"переводчик",
    r"\bsmm\b", r"смм", r"контент", r"таргетолог", r"маркетолог", r"авитолог", r"директолог",
    r"менеджер", r"(?<!(ии|ai)[- ])ассистент", r"помощник", r"продаж", r"администратор", r"модератор",
    r"оператор", r"модел[ьией]",
    r"\bseo\b", r"продвижени",
]
ROLE_DEV = [
    r"разработчик", r"программист", r"developer", r"\bdev\b", r"верстальщик", r"ботмейкер",
    r"тех\.?\s?спец", r"техническ\w+ специалист", r"автоматизатор", r"full[- ]?stack", r"фулстек",
    r"backend", r"бэкенд", r"frontend", r"фронтенд", r"интегратор", r"вайбкод",
]

# --- Сильные признаки разработки ---
DEV_STRONG: dict[str, list[str]] = {
    "Telegram-боты и mini apps": [
        r"телеграм[а-яё]*[- ]?бот", r"telegram[- ]?бот", NB + r"тг[- ]?бот", r"чат[- ]?бот",
        r"mini[- ]?app", r"мини[- ]?апп", r"\baiogram\b", r"\btelebot\b", r"botfather", r"bothelp", r"salebot",
        BOT + r".{0,40}(телеграм|telegram|" + NB + r"тг" + NA + ")",
        r"(телеграм|telegram|" + NB + r"тг" + NA + r").{0,40}" + BOT,
        r"(сделать|создать|написать|разработать|доработать|настроить|подключить|нужен|нужно)\s+(telegram[- ]?|тг[- ]?|телеграм[- ]?)?" + BOT,
        r"автоворонк",
        r"(подключить|связать|интегрировать|соединить)\s+(\w+\s+){0,2}" + BOT,
        BOT + r".{0,30}(по|через)\s+api",
    ],
    "Сайты и веб": [
        r"(сделать|создать|разработать|разработк\w*|создани\w*|доработ\w*|исправить|починить|сверстать|перенести|собрать|обновить|нужен|нужна|нужно|написать)\s+(\w+\s+){0,3}(сайт|лендинг|landing|веб[- ]?приложени|интернет[- ]магазин|портал)",
        r"(сайт|лендинг|landing)\w*\s+(под ключ|на (tilda|тильд|wordpress|вордпресс|react|vue|html|modx))",
        r"(ошибк|корректировк|правк|баг)\w*.{0,20}(на|в)\s+сайт", r"(на|в)\s+сайте.{0,30}(ошибк|баг|исправ|починить)",
        r"сайт[- ]?визитк", r"лендинг", r"landing", r"в[её]рстк", r"сверстать", r"верстальщик",
        r"веб[- ]?приложени", r"web[- ]?app", r"интернет[- ]магазин\w*\s+(на|под ключ|разработ)",
        r"доработ\w+\s+(сайт|код)", r"личн\w+ кабинет", r"админ[- ]?(к|панел)", r"админк",
        r"веб[- ]?разработчик|программист", r"\b(wordpress|modx|next\.?js|react|vue|django|laravel)\b",
        r"(разработать|сделать|создать|написать|доработать)\s+(\w+\s+){0,2}(мобильн\w+\s+)?приложени",
        r"доработ\w+\s+(\w+\s+){0,2}приложени",
    ],
    "Автоматизация и скрипты": [
        r"парсер|парсинг|спарсить|распарсить", NB + r"скрипт", r"\bn8n\b", r"make\.com", r"\bzapier\b", r"integromat",
        r"автоматизаци\w+\s+(\w+\s+){0,2}(бизнес|процесс|заяв|отч[её]т|рутин|работ|документ|рассыл|продаж|запис|учет|учёт|склад|таблиц)",
        r"автоматизир", r"\bapi\b.{0,30}интеграц|интеграц\w+.{0,30}\bapi\b",
        r"интеграц\w+\s+(с\s+)?(\w+\s+){0,2}(crm|срм|сервис|плат[её]ж|оплат|telegram|телеграм|1с|битрикс|amocrm|getcourse)",
        r"(\bcrm\b|битрикс24|bitrix24|amocrm).{0,50}(разработ|сделать|создать|настро|доработ|внедр|интеграц|задач)",
        r"(разработать|сделать|создать|написать|доработать|настроить)\s+(\w+\s+){0,2}(crm|срм)",
        r"\bpython\b|\bпитон\b", r"google apps script", r"макрос", r"backend|бэкенд|frontend|фронтенд",
        r"(исправить|починить|доработать|написать)\s+(\w+\s+){0,2}код",
        r"(настроить|настройка)\s+(\w+\s+){0,3}(рассыл|оплат|воронк|getcourse|геткурс|письм)",
        r"техническ\w+ реализаци|техреализаци",
    ],
    "Интеграции с ИИ": [
        NB + r"(ии|ai)[- ]?(агент|бот)", r"нейро[- ]?(ассистент|сотрудник|бот)",
        r"интеграц\w+\s+(с\s+)?(нейросет|ии" + NA + r"|ai\b|gpt|chatgpt|gigachat|llm)",
        r"(подключить|внедрить|встроить|интегрировать)\s+(\w+\s+){0,2}(нейросет|chatgpt|gpt|gigachat|claude|llm|ии" + NA + r"|ai\b)",
        r"(gigachat|chatgpt|openai|claude|llm|deepseek)\s*api|api\s*(openai|chatgpt|gigachat)",
        r"\brag\b",
    ],
}
# Контент/дизайн вместо разработки: «тексты для сайта», «дизайн лендинга», «логотип для бота».
NON_DEV_FOR_OBJECT = [
    r"(текст\w*|описани\w*|стать[июя]\w*|копирайт\w*)\s+(для|на|к)\s+(сайт|лендинг|бот)",
    r"(дизайн|редизайн)\w*\s+(\w+\s+){0,2}(сайт|лендинг|бот|mini|приложени|интерфейс)",
    r"(обложк|аватар|баннер|логотип)\w*\s+(для\s+)?(\w+\s+){0,2}(сайт|бот|канал|telegram|телеграм)",
    r"(наполнени|заполнени)\w*\s+сайт", r"(продвижени|раскрутк|seo)\w*\s+(\w+\s+){0,1}сайт",
    r"(веден\w+|администрир\w+|наполнени\w+)\s+(\w+\s+){0,2}(бот|канал|сайт)",
]
# Не-IT тема в шапке.
NON_DEV_TOPIC = [
    r"логотип", r"баннер", r"инфографик", r"карточк\w*\s+(товар|для|wb|ozon|wildberries|озон|вб)", r"презентац",
    r"монтаж", r"рилс", r"reels", r"\bвидео", r"ролик", r"мультик", r"мультфильм", r"анимац", r"озвучк",
    r"копирайт", r"\bстать[июя]", r"seo[- ]текст", r"\bтекст", r"\bsmm\b", r"смм", r"таргет", r"сторис",
    r"генерац\w+\s+(картин|изображен|фото|видео|ролик)", r"ai[- ]?(видео|фото|картин|креатор)", r"ии[- ]?(видео|фото|картин|креатор)",
    r"обложк", r"превью", r"иллюстрац", r"figma", r"фигма",
]
SELF_PROMO = [
    r"\bделаю\b", r"\bсоздаю\b", r"\bразрабатываю\b", r"\bразработаю\b", r"\bсделаю\b", r"\bнастрою\b",
    r"\bпишу\b.{0,20}(бот|сайт|код)", r"\bищу (заказ|клиент|проект)", r"\bмо[её] портфолио\b", r"портфолио\s*:",
    r"\bмои (работы|кейсы|услуги)\b", r"\bберу заказы\b", r"\bпринимаю заказы\b", r"\bпредлагаю\b",
    r"\bя\s+(\w+\s+){0,2}(разработчик|программист|ботмейкер|веб-мастер)\b", r"#резюме", r"#помогу",
    r"\bпомогу\b.{0,30}(сделать|создать|настроить|разработать)",
]
# Найм в штат / в команду надолго (для режима IT проверяем отдельно и мягче: «#вакансия» в каналах часто = разовый заказ).
STAFF = [
    r"в штат\b", r"штатн\w+ (основ|форм|работ|сотрудник)", r"полная занятость", r"full[- ]?time", r"фултайм",
    r"на постоянную (основу|работу)", r"постоянная работа", r"занятость:\s*полн", r"\bв офис[е]?\b", r"гибрид",
    r"оформлени[ея] по тк", r"\bоклад\b", r"собеседовани", r"заработная плата", r"после налогов", r"на руки",
    r"₽\s*/\s*мес", r"руб\w*\s*/\s*мес", r"\$\s*/\s*мес", r"в месяц", r"обязанности:",
    r"\bsenior\b", r"\bmiddle\b", r"\bjunior\b", r"\blead\b", r"data scientist", r"график работы",
    r"\bкомпания:", r"адрес офиса",
]

_SKIP_LINE = re.compile(
    r"(\[[^\]]{0,30}\]|есть работа|объявление|вакансия по тематике|мир фриланса|\[свежая|\[удал|#удал[её]нка\]?$|#ищу$|"
    r"вакансия:?$|тех\.?\s?спец$|#тех\.?\s?спец)", re.I)


def head_lines(body: str) -> str:
    """Шапка: первые две содержательные строки (без служебных заголовков канала)."""
    lines = [ln.strip() for ln in body.splitlines()]
    lines = [ln for ln in lines if len(ln) > 3 and not _SKIP_LINE.search(ln)]
    lines = [re.sub(r"^[^\wа-яё#]+", "", ln, flags=re.I) for ln in lines]
    return " ".join(lines[:2])[:220].lower()


def _first_line(body: str) -> str:
    lines = [ln.strip() for ln in body.splitlines()]
    lines = [ln for ln in lines if len(ln) > 3 and not _SKIP_LINE.search(ln)]
    lines = [re.sub(r"^[^\wа-яё#]+", "", ln, flags=re.I) for ln in lines]
    return lines[0][:160].lower() if lines else ""


def _staff_scope(body: str, head: str) -> str:
    tags = " ".join(re.findall(r"#[\wа-яё]+", body.lower())[:6])
    return head + " " + tags


def staff_hit(body: str) -> list[str]:
    return _find(STAFF, body.lower())


def it_dev_check(text: str) -> tuple[bool, str | None, str]:
    """(подходит, категория, причина). Резюме/реклама/явный штат отсекаются раньше, в classify_bucket."""
    body = strip_channel_footer((text or "").strip())
    low = body.lower()
    head = head_lines(body)

    promo = _find(SELF_PROMO, low)
    if promo:
        return False, None, f"мимо: самореклама исполнителя ({promo[0]})"

    strong: dict[str, str] = {}
    strong_head: dict[str, str] = {}
    for cat, pats in DEV_STRONG.items():
        h = _find(pats, low)
        if h:
            strong[cat] = h[0]
        hh = _find(pats, head)
        if hh:
            strong_head[cat] = hh[0]

    role_dev_head = _find(ROLE_DEV, head)
    first = _first_line(body)
    if role_dev_head and _find(ROLE_NON_DEV, first) and not _find(ROLE_DEV, first):
        role_dev_head = []  # в первой строке не-разработчик (#Illustrator, AI Artist…), «разработчик» дальше — описание компании
    role_non_head = _find(ROLE_NON_DEV, _first_line(body) or head)
    if not role_non_head and not role_dev_head:
        role_non_head = _find(ROLE_NON_DEV, head)
    if role_non_head and (not role_dev_head or _find(ROLE_NON_DEV, first)):
        return False, None, f"мимо: нужен не разработчик ({role_non_head[0]})"

    nd_obj = _find(NON_DEV_FOR_OBJECT, low)
    if nd_obj and not strong_head and not role_dev_head:
        return False, None, f"мимо: не разработка, а контент/дизайн ({nd_obj[0]})"

    nd_head = _find(NON_DEV_TOPIC, head)
    if nd_head and not strong_head and not role_dev_head:
        return False, None, f"мимо: не IT-разработка ({nd_head[0]})"

    if strong or role_dev_head:
        st = staff_hit(body)
        if st:
            return False, None, f"мимо: вакансия в штат ({st[0]})"
        if strong:
            cat = next(iter(strong_head), None) or next(iter(strong))
            why = strong_head.get(cat) or strong[cat]
            return True, cat, f"IT-разработка: {cat} ({why})"
        return True, "Разработка (прочее)", f"IT-разработка: ищут разработчика ({role_dev_head[0]})"
    return False, None, "мимо: нет признаков IT-разработки"
