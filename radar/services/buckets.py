"""Три корзины заказов (только ключевые слова, без сети).

«Могу взять сам» (A) — шесть категорий:
  1 Telegram-боты, mini apps, чат-боты;  2 автоматизация бизнеса и процессов;
  3 генерация картинок и фото (в т. ч. новогодних);  4 генерация коротких видео и роликов;
  5 простые сайты и лендинги, вёрстка;  6 интеграции с ИИ и нейросетями (GigaChat, Claude и др.).
«Агентам» (B) — прочее, что может взять команда: дизайн, контент/SMM, тексты, монтаж, сложные сайты (Битрикс, 1С, магазины), продажи.
«Мимо» (C) — не заказ, резюме, реклама, вакансия в штат, физическая работа. Не присылаем, только логируем.

Старый режим «только Telegram-боты» остаётся в radar/services/bots_filter.py и включается настройкой bots_only=1
(тогда присылаются только заказы с категорией «Telegram-боты»).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from radar.services.bots_filter import BOTS_ONLY_VACANCY_PATTERNS, is_telegram_bot_order
from radar.services.it_filter import it_dev_check
from radar.services.prefilter import AD_PATTERNS, MIN_TEXT_LEN, RESUME_PATTERNS, _find, strip_channel_footer

BUCKET_A, BUCKET_B, BUCKET_C = "A", "B", "C"

# Режим «только IT-разработка»: присылаем только заказы на разработку (корзина A),
# дизайн/видео/тексты/SMM и прочее не-IT не присылаем.
IT_DEV_ONLY = True
# Слова HARD_NO, которые часто встречаются внутри нормального заказа на разработку
# («фото интерьера» на лендинге кофейни, «оборудование» в каталоге, IoT/MQTT-интеграции).
_HARD_OK_FOR_DEV = re.compile(r"интерьер|оборудовани|mqtt|iot", re.I)
_SOFT_AD = re.compile(r"курс|вебинар|интенсив|марафон|воркшоп", re.I)
BUCKET_LABELS = {BUCKET_A: "🟢 Могу взять сам", BUCKET_B: "🔵 Агентам"}
CAT_BOTS = "Telegram-боты и mini apps"
CAT_AUTO = "Автоматизация бизнеса"
CAT_IMG = "Генерация картинок и фото"
CAT_VIDEO = "Генерация видео и роликов"
CAT_SITE = "Сайты и лендинги"
CAT_AI = "Интеграции с ИИ"

EXTRA_RESUME = [
    r"\bменя зовут\b",
    r"\bищу (заказ|клиент|подработк|сотрудничеств)",
    r"\bоткрыт к\b",
    r"\bпринимаю заказы\b",
    r"\bберу (в работу|заказы)\b",
    r"\bготов (взять|выполнить|поработать)\b",
    r"\bмо[её] портфолио\b",
    r"\bзанимаюсь\b.{0,40}\b(лет|года|год)\b",
    r"\bспециализируюсь\b",
    r"\bстоимость (работ|услуг)",
]
EXTRA_AD = [
    r"вебинар",
    r"\bкурс(ы|е|а)?\b",
    r"марафон",
    r"интенсив",
    r"воркшоп",
    r"\bпроведу\b",
    r"бесплатн\w+ (урок|встреч|консультац)",
    r"как (брать|фрилансеру|выстроить|найти|заработать)",
    r"для пишущих",
    r"подпишись",
    r"жалоба на вакансию",
    r"сайт, где собран",
    r"обучать искусственн",
    r"тренер ии",
    r"искать клиентов",
    r"не умеют",
]
_SOFT = ("для отклика", "опыт", "в команду", "qa")
VACANCY = [p for p in BOTS_ONLY_VACANCY_PATTERNS if not any(s in p for s in _SOFT)] + [
    r"#вакансия\b",
    r"зарплата",
    r"₽\s*/\s*мес",
    r"в месяц",
    r"стаж[её]р",
    r"занятость\s*:?\s*\d",
    r"\d\s*[–-]\s*\d+\s*раб",
    r"полный (рабочий )?день",
    r"график \d/\d",
    r"обязанности:",
]
# Работа не из чата: съёмка, курьер, звонки, 3D, CAD и т. п.
HARD_NO = [
    r"съ[её]мк", r"фотосесси", r"фотограф\b", r"курьер", r"водител", r"грузчик", r"колл[- ]центр", r"обзвон",
    r"холодн\w* звонк", r"оператор (чат|колл)", r"\b3d\b", r"3d[- ]?модел", r"blender", r"autocad", r"автокад",
    r"чертеж", r"чертёж", r"интерьер", r"\bmqtt\b", r"\biot\b", r"оборудовани", r"тестировщик", r"прослушивани",
    r"устн\w* перевод", r"\bоператор\b", r"концепт-художник",
]
# Сложные сайты и системы -> «Агентам».
COMPLEX_SITE = [r"битрикс", r"bitrix", r"\b1[сc]\b", r"интернет[- ]магазин", r"opencart", r"magento", r"highload", r"маркетплейс-платформ"]

# Категории «Могу взять сам»: STRONG — достаточно одного совпадения где угодно; WEAK — считается в заголовке или набором.
CATS_A: dict[str, dict[str, list[str]]] = {
    CAT_IMG: {
        "strong": [
            r"генерац\w+ (картин|изображен|фото|иллюстрац|арт)",
            r"генерир\w+ (картин|изображен|фото|иллюстрац)",
            r"нейро[- ]?(картин|фото|иллюстрац|арт)",
            r"нейросет\w* (картин|изображен|фото|иллюстрац)",
            r"(?<![а-яёa-z])(ии|ai)[- ]?(картин|фото|изображен|иллюстрац|арт|аватар)",
            r"новогодн\w+ (картин|открытк|изображен|креатив|фото|иллюстрац|баннер)",
            r"midjourney|stable diffusion|\bflux\b|dall-?e|kandinsky|кандинск",
        ],
        "weak": [r"картинк|изображен|открытк"],
    },
    CAT_VIDEO: {
        "strong": [
            r"видеоролик",
            r"(?<![а-яёa-z])(ии|ai)[- ]?(ролик|видео|клип)",
            r"нейро[- ]?видео|нейросет\w* видео",
            r"генерац\w+ (видео|ролик)|генерир\w+ (видео|ролик)",
            r"\bsora\b|\bkling\b|\brunway\b|\bveo\b|higgsfield|hailuo|seedance|\bpika\b",
            r"рилс|reels?\b",
            r"коротк\w+ (видео|ролик)|\bshorts\b",
        ],
        "weak": [r"\bролик", r"\bклип"],
    },
    CAT_SITE: {
        "strong": [
            r"лендинг|landing",
            r"в[её]рстк|верстальщик|\btilda\b|тильда|\bwix\b|\bwordpress\b|вордпресс|tilda",
            r"(создан|разработк|сдела|созда|запуск)\w*\s+(простого |одностраничного |небольшого |промо)?(сайт|веб[- ]?сайт)",
            r"(?<![а-яёa-z])сайт(а|у|ом|е|ы|ов)?\s+(визитк|на tilda|на тильде)|одностраничн",
        ],
        "weak": [],
        "title_only": [r"(?<![а-яёa-z])сайт"],
    },
    CAT_AUTO: {
        "strong": [
            r"автоматизаци\w+ (бизнес|процесс|продаж|заявок|отчет|отчёт|рутин|работ|документ|поддержк)",
            r"автоматизир",
            r"\bn8n\b|make\.com|integromat|zapier",
            r"парсер|парсинг|спарсить|парсить",
            r"\bcrm\b|амо ?crm|amocrm|битрикс24 ?интеграц",
            r"web-?hook|вебхук|google apps script|скрипт",
        ],
        "weak": [r"автоматизаци", r"\bapi\b", r"\bpython\b|питон", r"интеграци"],
    },
    CAT_AI: {
        "strong": [
            r"gigachat|гигачат|\bclaude\b|\bllm\b|openai|deepseek|yandex ?gpt|яндекс ?gpt|chat ?gpt",
            r"(?<![а-яёa-z])(ии|ai)[- ]?(агент|ассистент|помощник|бот|сотрудник)|нейро[- ]?(ассистент|сотрудник|бот)",
            r"api[- ]?интеграц|интеграци\w+ (с )?(нейросет|ии\b|ai\b|gpt|api)",
            r"промпт|prompt",
        ],
        "weak": [r"нейросет", r"(?<![а-яёa-z])ии(?![а-яёa-z])", r"(?<![a-z])ai(?![a-z])", r"\bgpt\b"],
    },
}
ORDER_STRONG = [
    r"нужен|нужна|нужно|нужны|необходим|\bнадо\b",
    r"\bищу\b|\bищем\b|\bищет\b|\bищут\b",
    r"требуется|требуются",
    r"кто (может|сможет|сделает|возьм\w+)",
    r"\bсделать\b|\bсоздать\b|\bразработать\b|\bнаписать\b|\bнарисовать\b|\bсверстать\b|\bдоработать\b",
    r"\bбюджет\b|💰|\bоплата\b|\bтз\b|техническ\w+ задани",
    r"\bзаказ\b",
]
B_ROLE_TITLE = r"дизайнер|копирайтер|smm|смм|таргетолог|редактор|менеджер|ассистент|администратор|аналитик|ретушёр|ретушер|маркетолог"
TOPIC_B: dict[str, list[str]] = {
    "SMM и контент": [r"\bsmm\b|смм|сторис|stories|контент|соцсет|ведени\w+ (аккаунт|блог|канал|страниц)|постинг|таргет|продвижени|блогер|\bугц\b"],
    "Тексты": [r"копирайт|рерайт|\bстать[июя]|\bтекст(ы|ов|а)\b|сценари|редактор|корректор|транскрибац|расшифровк|перевод"],
    "Дизайн": [r"дизайн|логотип|айдентик|баннер|обложк|превью|инфографик|макет|карточк\w+ (товар|для маркетплейс)|презентац|питч[- ]?дек|иллюстрац|ретуш"],
    "Монтаж и видео": [r"монтаж|видеограф|видеомейкер|motion|моушн|анимац|аниматор|\bвидео"],
    "Продажи и поддержка": [r"продаж|лидоген|ассистент|администратор|модератор|саппорт|поддержк|\bпомощник\b"],
    "Разработка (прочее)": [r"разработчик|программист|backend|бэкенд|frontend|фронтенд|приложени"],
    "Таблицы и данные": [r"таблиц|\bexcel\b|эксель|аналитик"],
}


# --- канал metaboxwork: «ЕСТЬ РАБОТА» = заказ, «Я СПЕЦИАЛИСТ» = резюме, хэштеги #роль@metaboxwork подсказывают корзину.
VACANCY_STRICT = [
    r"\bоклад\b", r"оформлени[ея] по тк", r"по трудовому", r"трудоустройств", r"полная занятость", r"full[- ]?time",
    r"фултайм", r"в штат\b", r"штатн\w+ (основ|форм|работ|сотрудник)", r"на постоянную (основу|работу)",
]
_TAG_RE = re.compile(r"#([\wа-яё]+)@metaboxwork", re.I)
TAGS_A = {"aiкреатор", "иикреатор", "ai_креатор", "ии_креатор"}
TAGS_B = {
    "смм": "SMM и контент", "ассистент": "Продажи и поддержка", "помощник": "Продажи и поддержка",
    "монтажер": "Монтаж и видео", "монтажёр": "Монтаж и видео", "монтаж": "Монтаж и видео",
    "контентменеджер": "SMM и контент", "дизайнер": "Дизайн", "копирайтер": "Тексты",
}


def _tags(text: str) -> set[str]:
    return {m.group(1).lower() for m in _TAG_RE.finditer(text or "")}


def _is_metabox(text: str, channel: str | None) -> bool:
    return (channel or "").lower() == "metaboxwork" or bool(re.match(r"\s*(есть работа|я специалист)", text or "", re.I)) or bool(_tags(text))


@dataclass(slots=True)
class BucketDecision:
    bucket: str  # A | B | C
    category: str | None
    reason: str

    @property
    def send(self) -> bool:
        return self.bucket in (BUCKET_A, BUCKET_B)


def _title(body: str) -> str:
    lines = [re.sub(r"^[^\wа-яё#]+", "", ln.strip(), flags=re.I) for ln in body.splitlines()]
    lines = [ln for ln in lines if len(ln) > 3 and not re.match(r"(есть работа|объявление|вакансия|#удал[её]нка|#ищу)", ln, re.I)]
    return " ".join(lines[:2])[:200].lower()


def _score(cat: dict[str, list[str]], title: str, low: str) -> tuple[int, str]:
    best = 0
    why = ""
    for p in cat["strong"]:
        m = re.search(p, low, flags=re.I)
        if m:
            sc = 4 if re.search(p, title, flags=re.I) else 3
            if sc > best:
                best, why = sc, m.group(0)
    for p in cat.get("title_only", []):
        m = re.search(p, title, flags=re.I)
        if m and best < 3:
            best, why = 3, m.group(0)
    weak_hits = [m.group(0) for p in cat["weak"] if (m := re.search(p, low, flags=re.I))]
    weak_title = [p for p in cat["weak"] if re.search(p, title, flags=re.I)]
    wsc = min(3, 3 * len(weak_title) + (len(weak_hits) - len(weak_title)))
    if wsc > best and weak_hits:
        best, why = wsc, weak_hits[0]
    return best, why


def classify_bucket(text: str, channel: str | None = None) -> BucketDecision:
    body = strip_channel_footer((text or "").strip())
    if len(body) < MIN_TEXT_LEN:
        return BucketDecision(BUCKET_C, None, "мимо: слишком короткий или без текста")
    low = body.lower()
    title = _title(body)
    metabox = _is_metabox(body, channel)
    tags = _tags(body)
    if re.match(r"\s*я специалист", low):
        return BucketDecision(BUCKET_C, None, "мимо: резюме («Я СПЕЦИАЛИСТ»)")

    checks = [("резюме исполнителя", RESUME_PATTERNS + EXTRA_RESUME), ("реклама/служебный пост", AD_PATTERNS + EXTRA_AD), ("вакансия в штат", VACANCY_STRICT if metabox else VACANCY)]
    if IT_DEV_ONLY:
        # В IT-каналах «#вакансия» и слово «вакансия» часто значат разовый заказ — штат проверяем по явным признакам.
        checks[2] = ("вакансия в штат", VACANCY_STRICT)
    for name, pats in checks:
        hit = _find(pats, body)
        if hit and IT_DEV_ONLY and name.startswith("реклама") and all(_SOFT_AD.search(h) for h in hit):
            # «курс», «вебинар» и т. п. часто встречаются внутри заказа (онлайн-школа заказывает бота/сайт).
            if it_dev_check(body)[0]:
                continue
        if hit:
            return BucketDecision(BUCKET_C, None, f"мимо: {name} ({hit[0]})")

    if IT_DEV_ONLY:
        ok, cat_it, why_it = it_dev_check(body)
        if not ok:
            return BucketDecision(BUCKET_C, None, why_it)
        hard = [h for h in _find(HARD_NO, low) if not _HARD_OK_FOR_DEV.search(h)]
        if hard:
            return BucketDecision(BUCKET_C, None, f"мимо: работа не из чата ({hard[0]})")
        return BucketDecision(BUCKET_A, cat_it, why_it)

    bot_ok, bot_why = is_telegram_bot_order(body)
    if bot_ok:
        return BucketDecision(BUCKET_A, CAT_BOTS, bot_why)
    has_order = bool(_find(ORDER_STRONG, low)) or (metabox and bool(re.match(r"\s*есть работа", low)))
    if not has_order:
        return BucketDecision(BUCKET_C, None, "мимо: нет признаков заказа (нужен/ищу/требуется…)")

    hard = _find(HARD_NO, low)
    if hard:
        return BucketDecision(BUCKET_C, None, f"мимо: работа не из чата ({hard[0]})")

    complex_site = _find(COMPLEX_SITE, low)
    if complex_site:
        return BucketDecision(BUCKET_B, "Сложные сайты и системы", f"агентам: {complex_site[0]}")

    scores = {c: _score(p, title, low) for c, p in CATS_A.items()}
    cat, (sc, why) = max(scores.items(), key=lambda kv: kv[1][0])
    if tags & TAGS_A:  # #aiкреатор / #иикреатор -> «Могу взять сам» (видео или картинки)
        if cat not in (CAT_IMG, CAT_VIDEO) or sc < 3:
            video = re.search(r"видео|ролик|рилс|reels?|аватар|анимац|клип", low)
            cat = CAT_VIDEO if video else CAT_IMG
        return BucketDecision(BUCKET_A, cat, f"могу взять сам: {cat} (#{sorted(tags & TAGS_A)[0]})")
    btag = next((t for t in sorted(tags) if t in TAGS_B), None)
    if btag:  # хэштег роли (#смм, #ассистент, #монтажер, #контентменеджер…) -> «Агентам»
        return BucketDecision(BUCKET_B, TAGS_B[btag], f"агентам: {TAGS_B[btag]} (#{btag})")
    role = re.search(B_ROLE_TITLE, title)
    if sc >= 3 and not (role and sc < 4):
        return BucketDecision(BUCKET_A, cat, f"могу взять сам: {cat} ({why})")

    tb = {c: _find(p, low) for c, p in TOPIC_B.items()}
    tb = {c: h for c, h in tb.items() if h}
    if tb:
        in_title = {c: h for c, h in tb.items() if _find(TOPIC_B[c], title)}
        pool = in_title or tb
        c = max(pool, key=lambda k: len(pool[k]))
        return BucketDecision(BUCKET_B, c, f"агентам: {c} ({pool[c][0]})")
    return BucketDecision(BUCKET_C, None, "мимо: тема не определена")


def is_you_tone(text: str) -> bool:
    """Заказчик пишет на «ты» — тогда и черновик на «ты»."""
    return bool(re.search(r"(?<![а-яё])(ты|тебе|тебя|твой|твоя|твои|твоё|напиши|пиши)(?![а-яё])", (text or "").lower()))
