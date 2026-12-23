"""Классификатор быстрых разовых онлайн-заказов и отображение карточки."""

from __future__ import annotations

import pytest

from radar.keyboards import inline
from radar.services.buckets import (
    BUCKET_A,
    BUCKET_B,
    BUCKET_C,
    CAT_AI,
    CAT_BOTS,
    CAT_DESIGN,
    classify_bucket,
    is_you_tone,
)
from radar.services.cards import render_card
from radar.services.drafts import template_draft
from radar.texts import ru


def test_a_categories_synthetic():
    d = classify_bucket("Нужно подключить GigaChat к нашему сервису поддержки через API, ищем исполнителя")
    assert (d.bucket, d.category) == (BUCKET_A, CAT_AI)


@pytest.mark.parametrize(
    "text,bucket",
    [
        ("Нужен mini app в Telegram для записи клиентов, бюджет 30 000 ₽", BUCKET_A),
        ("Ищу специалиста: сделать 20 картинок через нейросеть Midjourney", BUCKET_C),
        ("Нужен сложный интернет-магазин на Битриксе с интеграцией 1С", BUCKET_C),
        ("Требуется копирайтер для написания статей, оплата за статью", BUCKET_A),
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
    base = {
        "id": 7,
        "url": "https://t.me/x/1",
        "channel": "x",
        "posted_at": "2026-12-15T10:00:00+00:00",
        "text": "Нужен Telegram-бот для записи",
        "category": CAT_BOTS,
        "bucket": BUCKET_A,
        "contact_kind": "direct",
        "contact": "@client",
        "contact_url": "https://t.me/client",
    }
    base.update(kw)
    return base


def test_card_has_bucket_label_yes_button_and_draft_button():
    a = render_card(_post())
    assert a.startswith(f"🤖 <b>{CAT_BOTS}</b>") and "<blockquote>" in a
    kb_a = inline.card(7, "https://t.me/x/1", post=_post())
    assert kb_a.inline_keyboard[0][0].text == ru.BTN_YES_CHAT
    assert any(b.callback_data == "d:7" for row in kb_a.inline_keyboard for b in row)
    b_post = _post(bucket=BUCKET_B, category=CAT_DESIGN)
    assert render_card(b_post).startswith(f"🔵 <b>Агентам</b> · 🎨 {CAT_DESIGN}")
    kb_b = inline.card(7, "https://t.me/x/1", post=b_post)
    assert not any((b.callback_data or "").startswith("d:") for row in kb_b.inline_keyboard for b in row)
    data = {b.callback_data for row in kb_a.inline_keyboard for b in row if b.callback_data}
    assert {"t:7", "l:7", "x:7"} <= data


def test_draft_template_no_calls_no_invented_numbers():
    for text in ("Нужен бот, напиши мне", "Требуется бот для записи клиентов"):
        d = template_draft(_post(text=text))
        assert "созвон" not in d.lower() and "позвон" not in d.lower()
        assert "переписк" in d.lower()
        assert "Артём" in d


def test_metabox_rules():
    assert classify_bucket("Я СПЕЦИАЛИСТ\nAI-креатор, делаю ролики", "metaboxwork").bucket == BUCKET_C
    assert classify_bucket("ЕСТЬ РАБОТА\nSMM-менеджер на ведение соцсетей и 30 постов в месяц #smm@metaboxwork", "metaboxwork").bucket == BUCKET_C
    d = classify_bucket("ЕСТЬ РАБОТА\nСделать серию ИИ-картинок для бренда #aiкреатор@metaboxwork", "metaboxwork")
    assert d.bucket == BUCKET_C
