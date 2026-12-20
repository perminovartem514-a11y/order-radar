"""Классификатор (с 20.12.2026 — режим «только IT-разработка») на живых постах из каналов (tests/samples/buckets_live.json) и синтетике."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from radar.keyboards import inline
from radar.services.buckets import BUCKET_A, BUCKET_B, BUCKET_C, classify_bucket, is_you_tone
from radar.services.cards import render_card
from radar.services.drafts import template_draft

SAMPLES = json.loads((Path(__file__).parent / "samples" / "buckets_live.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("s", SAMPLES, ids=[f"{x['bucket']}-{x['id']}" for x in SAMPLES])
def test_live_samples(s):
    d = classify_bucket(s["text"], s["channel"])
    assert d.bucket == s["bucket"], d
    assert d.category == s["category"], d


def test_a_categories_live_and_synthetic():
    live = {s["category"] for s in SAMPLES if s["bucket"] == BUCKET_A}
    assert live <= {"Автоматизация и скрипты", "Telegram-боты и mini apps", "Сайты и веб", "Интеграции с ИИ", "Разработка (прочее)"}
    d = classify_bucket("Нужно подключить GigaChat к нашему сервису поддержки через API, ищем исполнителя")
    assert (d.bucket, d.category) == (BUCKET_A, "Интеграции с ИИ")


@pytest.mark.parametrize(
    "text,bucket",
    [
        ("Нужен mini app в Telegram для записи клиентов, бюджет 30 000 ₽", BUCKET_A),
        ("Ищу специалиста: сделать 20 новогодних картинок через нейросеть Midjourney", BUCKET_C),
        ("Нужен сложный интернет-магазин на Битриксе с интеграцией 1С", BUCKET_A),
        ("Требуется копирайтер для написания статей, оплата за статью", BUCKET_C),
        ("Привет! Меня зовут Иван, я дизайнер, ищу заказы, портфолио по ссылке", BUCKET_C),
        ("Нужен фотограф на съёмку каталога в студии", BUCKET_C),
        ("ок", BUCKET_C),
    ],
)
def test_synthetic(text, bucket):
    assert classify_bucket(text).bucket == bucket


def test_you_tone():
    assert is_you_tone("Нужен бот, напиши мне в лс")
    assert not is_you_tone("Требуется разработчик, пишите в личные сообщения")


def _post(**kw):
    base = {"id": 7, "url": "https://t.me/x/1", "channel": "x", "posted_at": "2026-12-15T10:00:00+00:00",
            "text": "Нужен Telegram-бот для записи", "category": "Telegram-боты и mini apps", "bucket": "A",
            "contact_kind": "direct", "contact": "@client", "contact_url": "https://t.me/client"}
    base.update(kw)
    return base


def test_card_has_bucket_label_first_and_draft_button_only_for_a():
    a = render_card(_post())
    assert a.startswith("<b>🟢 Могу взять сам</b> · Telegram-боты и mini apps")
    kb_a = inline.card(7, "https://t.me/x/1", post=_post())
    assert any(b.callback_data == "d:7" for row in kb_a.inline_keyboard for b in row)
    b_post = _post(bucket="B", category="Дизайн")
    assert render_card(b_post).startswith("<b>🔵 Агентам</b> · Дизайн")
    kb_b = inline.card(7, "https://t.me/x/1", post=b_post)
    assert not any((b.callback_data or "").startswith("d:") for row in kb_b.inline_keyboard for b in row)
    data = {b.callback_data for row in kb_a.inline_keyboard for b in row if b.callback_data}
    assert {"t:7", "l:7", "x:7"} <= data  # Взять / Позже / Отмена на месте


def test_draft_template_no_calls_no_invented_numbers():
    for text, tone in (("Нужен бот, напиши мне", "ты"), ("Требуется бот для записи клиентов", "вы")):
        d = template_draft(_post(text=text))
        assert "созвон" not in d.lower() and "позвон" not in d.lower()
        assert not any(ch.isdigit() for ch in d), d
        assert ("уточни," if tone == "ты" else "уточните,") in d
        assert d.rstrip().endswith("Артём")


META_WORK = """ЕСТЬ РАБОТА 🩶

Видеоролик для автосервиса 🥀

Создать 15-секундный ролик с помощью ИИ

📌 Задачи:
— Сгенерировать видео

🤍 Требования:
— Умение работать с ИИ-инструментами

📍 Для отклика:
@some_client

#иикреатор@metaboxwork
#aiкреатор@metaboxwork"""


def test_metabox_rules():
    d = classify_bucket(META_WORK, "metaboxwork")
    assert d.bucket == BUCKET_C  # ИИ-ролик — генерация видео, не разработка
    resume = "Я СПЕЦИАЛИСТ 🩶\n\nAI-креатор: видео, мультфильмы, AI-реклама. Делаю ролики для брендов\n\n#aiкреатор@metaboxwork"
    assert classify_bucket(resume, "metaboxwork").bucket == BUCKET_C
    smm = "ЕСТЬ РАБОТА 🩶\n\nSMM-специалист для брендов\n\n📌 Задачи:\n— Вести соцсети\n\n🤍 Требования:\n— Опыт\n\n📍 Для отклика:\n@hr_person\n\n#смм@metaboxwork"
    d = classify_bucket(smm, "metaboxwork")
    assert d.bucket == BUCKET_C  # SMM — не IT-разработка
    cm = "ЕСТЬ РАБОТА 🩶\n\nКонтент-менеджер для сайта\n\nГенерировать тексты через ChatGPT по готовому промпту\n\n📍 Для отклика:\n@hr_person\n\n#контентменеджер@metaboxwork"
    assert classify_bucket(cm, "metaboxwork").bucket == BUCKET_C
    staff = "ЕСТЬ РАБОТА 🩶\n\nПомощник руководителя\n\n🔗 Условия:\n— Оклад 40 000 ₽ плюс KPI, график 5/2\n\n#ассистент@metaboxwork"
    assert classify_bucket(staff, "metaboxwork").bucket == BUCKET_C
