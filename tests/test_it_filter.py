"""Режим «только IT-разработка»: проходит разработка, отсекается не-IT и самореклама."""

import pytest

from radar.services.buckets import BUCKET_A, BUCKET_C, classify_bucket

PASS = [
    "Нужен Telegram-бот для записи клиентов, бюджет 20 000",
    "Ищу разработчика для простого лендинга кофейни. Сделать можно на Tilda или HTML",
    "Нужно написать парсер цен конкурентов на Python с выгрузкой в Google Sheets",
    "Нужно подключить GigaChat к нашему сервису поддержки через API, ищем исполнителя",
    "Требуется доработка сайта на WordPress: не работает форма обратной связи",
    "Нужен интернет-магазин на Tilda с оплатой, ищем исполнителя",
]
FAIL = [
    "Ищу дизайнера для логотипа и фирменного стиля, бюджет 5000",
    "Нужен монтажёр Reels для блога, оплата за ролик",
    "Нужно сгенерировать видео нейросетью Kling для рекламы",
    "Требуется копирайтер для SEO-текстов на сайт",
    "Ищем SMM-специалиста для ведения Instagram",
    "Нужен дизайн сайта в Figma, нужен веб-дизайнер",
    "Делаю Telegram-ботов и сайты на заказ, пишите в лс",
    "Требуется тексты для сайта компании, нужен автор",
]


@pytest.mark.parametrize("text", PASS)
def test_it_orders_pass(text):
    assert classify_bucket(text).bucket == BUCKET_A, classify_bucket(text)


@pytest.mark.parametrize("text", FAIL)
def test_non_it_rejected(text):
    assert classify_bucket(text).bucket == BUCKET_C, classify_bucket(text)
