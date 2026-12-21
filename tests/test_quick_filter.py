"""Тесты расширенного фильтра быстрых разовых онлайн-заказов, живых откликов Тёмы и карточки с кнопкой «Да»."""

from __future__ import annotations

import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from radar.keyboards import inline
from radar.services.buckets import (
    BUCKET_A,
    BUCKET_C,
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
    IT_DEV_ONLY,
    classify_bucket,
)
from radar.services.cards import render_card
from radar.services.drafts import is_safe_draft, make_draft, template_draft
from radar.texts import ru

POSITIVE_CASES = [
    ("Нужен Telegram-бот для записи клиентов в барбершоп, бюджет 15 000 ₽. Пишите @owner", None, CAT_BOTS),
    ("Нужен лендинг на Tilda для студии массажа, тексты готовы, бюджет 10 000 ₽", None, CAT_SITE),
    ("Ищу дизайнера сделать 5 карточек товара для WB (Wildberries) с инфографикой", None, CAT_DESIGN),
    ("Нужно оформить карточки для Ozon, 8 слайдов, фото товара есть, бюджет 6 000 ₽", None, CAT_DESIGN),
    ("Нужно сгенерировать короткое ИИ-видео в Kling для рекламы продукта, 15 сек", None, CAT_VIDEO),
    ("Написать скрипт-парсер цен конкурентов на Python с выгрузкой в Google Sheets", None, CAT_AUTO),
    ("Нужна бизнес-автоматизация заявок в n8n с интеграцией amoCRM и Telegram, бюджет 20 000 ₽", None, CAT_AUTO),
    ("Требуется сделать презентацию (питч-дек) на 12 слайдов в Figma, бюджет 8 000 ₽", None, CAT_DESIGN),
    ("Нужен логотип и баннер для канала, бюджет 5 000 ₽, пишите @brand_owner", None, CAT_DESIGN),
    ("Нужно сделать нейрофотосессию для бренда одежды через Midjourney / Flux, 10 фото", None, CAT_IMG),
    ("Нужно подключить GigaChat API и ИИ-агента к нашему сервису поддержки, ищем исполнителя", None, CAT_AI),
    ("ЕСТЬ РАБОТА\nAI-креатор: сделать короткий ИИ-ролик 10 секунд по референсу #aiкреатор@metaboxwork", "metaboxwork", CAT_VIDEO),
    # Расширенные категории: видео/монтаж, музыка/звук/озвучка, тексты/сценарии, разовый SMM/креативы
    ("Ищу монтажёра смонтировать 3 Reels с динамичными субтитрами до пятницы, исходники есть, бюджет 6 000 ₽", None, CAT_VIDEO),
    ("Нужен моушн-ролик 20 секунд в After Effects для презентации продукта, сдать за 2 дня", None, CAT_VIDEO),
    ("Нужен диктор озвучить рекламный ролик на 40 секунд, текст готов, бюджет 3 000 ₽", None, CAT_AUDIO),
    ("Требуется сведение и мастеринг подкаста (1 выпуск, 30 минут), убрать шумы, к среде", None, CAT_AUDIO),
    ("Ищу битмейкера написать авторский бит и короткий джингл для YouTube-канала, бюджет 7 000 ₽", None, CAT_AUDIO),
    ("Нужен копирайтер написать продающий текст для лендинга онлайн-курса, бюджет 5 000 ₽", None, CAT_TEXT),
    ("Требуется написать 5 сценариев для Reels/Shorts на тему ремонта, сдать до пятницы", None, CAT_TEXT),
    ("Нужно сделать 5 рекламных креативов для таргета в Telegram и ВК, бюджет 4 500 ₽", None, CAT_SMM),
    ("Ищу специалиста разово оформить Telegram-канал: шапка, описание, закреплённый пост", None, CAT_SMM),
]

NEGATIVE_CASES = [
    # Постоянное ведение SMM / соцсетей
    ("Ищем SMM-специалиста для ведения Instagram и Telegram-канала, 30 постов в месяц", None),
    ("ЕСТЬ РАБОТА\nКонтент-маркетолог в travel-компанию. Ведение соцсетей, контент-план на месяц.", "metaboxwork"),
    ("Требуется рилсмейкер и сторисмейкер на постоянку, выкладка постов каждый день", None),
    # Вакансии / 5-2 / оклад / штат
    ("Ищем Python-разработчика в штат, график 5/2, оформление по ТК, оклад 180 000 ₽/мес", None),
    ("Требуется дизайнер на постоянную работу, полная занятость, зарплата 90 000 в месяц", None),
    ("Нужен техспец для регулярного сопровождения онлайн-школы на полгода", None),
    # Сложные / крупные / долгие проекты
    ("Нужна разработка мобильного приложения с нуля под iOS/Android на Flutter", None),
    ("Требуется разработка крупного маркетплейса и ERP системы, highload, бюджет обсуждается", None),
    ("Ищем сеньор-разработчика / тимлида в команду на 3–6 месяцев для банковской системы", None),
    ("Нужна разработка игры на Unreal Engine / Unity, геймплей", None),
    # Офлайн
    ("Нужен фотограф на фотосъёмку каталога в студии в Москве, выезд на локацию", None),
    ("Требуется видеосъёмка ролика на месте и монтаж в офисе в Санкт-Петербурге", None),
    ("Ищем курьера на доставку документов по городу", None),
    # Резюме / самореклама
    ("Я СПЕЦИАЛИСТ\nAI-креатор: делаю видео, фото и дизайн. Меня зовут Анна, портфолио в лс", "metaboxwork"),
    ("Привет! Меня зовут Иван, я дизайнер, ищу заказы, принимаю заказы на карточки WB", None),
    ("Делаю Telegram-ботов и сайты на заказ, пишите в лс", None),
    # Спам / скам / платные биржи
    ("Новый заказ на kwork.ru: сделать логотип, откликнитесь по ссылке", None),
    ("Лёгкий заработок без вложений, казино и ставки 18+, пиши в лс", None),
]


def test_it_dev_only_is_disabled():
    assert IT_DEV_ONLY is False


@pytest.mark.parametrize("text,channel,expected_cat", POSITIVE_CASES)
def test_quick_filter_accepts_fast_online_orders(text, channel, expected_cat):
    d = classify_bucket(text, channel)
    assert d.bucket == BUCKET_A, f"Ожидали BUCKET_A, получили: {d}"
    assert d.category == expected_cat, f"Ожидали {expected_cat}, получили: {d}"


@pytest.mark.parametrize("text,channel", NEGATIVE_CASES)
def test_quick_filter_rejects_schedule_permanent_offline_resumes_spam(text, channel):
    d = classify_bucket(text, channel)
    assert d.bucket == BUCKET_C, f"Должно быть отсечено (BUCKET_C), получили: {d}"


@pytest.mark.parametrize(
    "cat",
    [CAT_BOTS, CAT_DESIGN, CAT_SITE, CAT_AUTO, CAT_AI, CAT_IMG, CAT_VIDEO, CAT_AUDIO, CAT_TEXT, CAT_SMM, CAT_OTHER, ""],
)
@pytest.mark.parametrize("tone_text", ["Нужно сделать карточки для WB, напиши мне", "Требуется выполнить задачу, пишите в лс"])
def test_template_draft_rules(cat, tone_text):
    post = {"text": tone_text, "category": cat}
    draft = template_draft(post)
    low = draft.lower()
    assert is_safe_draft(draft)
    assert not re.search(r"созвон|позвон|звонок|zoom|meet|видеовстреч", low)
    assert not re.search(r"seo[- ]?стат|медицинск\w+ образован|медобразован|корпораци", low)
    assert "переписк" in low
    assert "Артём" in draft


async def test_make_draft_uses_llm_and_falls_back_on_forbidden_words():
    post = {"text": "Нужен Telegram-бот для записи", "category": CAT_BOTS}
    good_provider = SimpleNamespace(
        name="GigaChat",
        complete=AsyncMock(
            return_value="Здравствуйте! Я Артём, разработчик Telegram-ботов. Могу быстро собрать такого бота под ключ. Подскажите основные сценарии? Удобно обсудить детали прямо здесь в переписке. Артём"
        ),
    )
    text, src = await make_draft(post, SimpleNamespace(provider=good_provider))
    assert src == "GigaChat" and "переписке" in text

    bad_provider = SimpleNamespace(
        name="GigaChat",
        complete=AsyncMock(return_value="Здравствуйте! Давайте созвонимся в Zoom завтра, у меня 10 лет опыта в SEO-статьях!"),
    )
    text2, src2 = await make_draft(post, SimpleNamespace(provider=bad_provider))
    assert src2 == "шаблон"
    assert "zoom" not in text2.lower() and "созвон" not in text2.lower()


def test_card_embeds_copyable_draft_and_yes_button():
    post_direct = {
        "id": 10,
        "url": "https://t.me/metaboxwork/99",
        "channel": "metaboxwork",
        "posted_at": "2026-12-22T09:00:00+00:00",
        "text": "ЕСТЬ РАБОТА\nНужен Telegram-бот <test> & API",
        "category": CAT_BOTS,
        "bucket": BUCKET_A,
        "contact_kind": "direct",
        "contact": "@client_mb",
        "contact_url": "https://t.me/client_mb",
    }
    draft = "Привет! Сделаю <бота> & API. Обсудим в переписке. Артём"
    html = render_card(post_direct, "new", draft=draft, draft_source="GigaChat")
    assert "<code>" in html and "</code>" in html
    assert "&lt;бота&gt; &amp; API" in html
    assert "<бота>" not in html
    assert len(html) < 4096

    kb_direct = inline.card(10, post_direct["url"], post=post_direct)
    assert kb_direct.inline_keyboard[0][0].text == ru.BTN_YES_CHAT
    assert kb_direct.inline_keyboard[0][0].url == "https://t.me/client_mb"

    post_no_contact = dict(post_direct, contact_kind="none", contact=None, contact_url=None)
    kb_post = inline.card(10, post_no_contact["url"], post=post_no_contact)
    assert kb_post.inline_keyboard[0][0].text == ru.BTN_YES_POST
    assert kb_post.inline_keyboard[0][0].url == "https://t.me/metaboxwork/99"


# --- Отсечка графиков и постоянной работы vs пропуск разовых дедлайнов ---
SCHEDULE_REJECT = [
    "Нужен Telegram-бот для записи. Работа по графику с 10 до 19, удалённо.",
    "Нужен лендинг на Tilda, работать с 9:00 до 18:00, отчёт в конце дня",
    "Ищем разработчика бота, график с 9:00 по 18:00 МСК",
    "Нужен дизайнер карточек для WB, работа 10:00-19:00, удалёнка",
    "Нужен монтажёр видео, график 2/2",
    "Нужен копирайтер на 5/2 в штат, удалённо",
    "Нужен дизайнер баннеров, по будням, 4 часа в день",
    "Нужен Telegram-бот, фиксированный график работы",
    "Нужны карточки для Ozon, регулярные задачи, оплата ежемесячно",
    "Нужен бот и ежемесячное сопровождение, ретейнер",
    "Нужен дизайнер презентаций на постоянной основе",
]
DEADLINE_PASS = [
    "Нужно сделать Telegram-бот для записи клиентов, сделать до пятницы, бюджет 15 000 ₽",
    "Нужен лендинг на Tilda до 25 декабря, бюджет 10 000",
    "Нужны 5 карточек товара для WB за 2–3 дня, фото есть",
    "Нужна презентация в Figma, нужно к понедельнику",
    "Нужен парсер на Python, срок сдачи до 20:00 завтра",
    "Нужно смонтировать видео для YouTube к среде, бюджет 8 000 ₽",
    "Нужна озвучка ролика на 1 минуту, сделать за 2 дня, бюджет 4 000 ₽",
]


@pytest.mark.parametrize("text", SCHEDULE_REJECT)
def test_schedule_and_recurring_rejected(text):
    d = classify_bucket(text)
    assert d.bucket == BUCKET_C, d


@pytest.mark.parametrize("text", DEADLINE_PASS)
def test_one_time_deadline_passes(text):
    d = classify_bucket(text)
    assert d.bucket == BUCKET_A, d


def test_classifier_prompt_has_schedule_rule():
    from radar.llm.prompts import SYSTEM_PROMPT

    assert "с 9 до 18" in SYSTEM_PROMPT and "до пятницы" in SYSTEM_PROMPT
