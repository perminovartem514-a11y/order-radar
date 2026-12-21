"""Классификатор заказов по корзинам (без сети, на базе quick_filter).

Все быстрые лёгкие разовые онлайн-заказы (боты, скрипты/автоматизация, нейросети/ИИ,
сайты/лендинги, дизайн и карточки маркетплейсов, ИИ-картинки и ИИ-видео) попадают в корзину A.
SMM, долгосрочные вакансии/штат/5-2, сложные крупные проекты, офлайн, резюме и реклама — в корзину C («Мимо»).

Режим «только Telegram-боты» остаётся в radar/services/bots_filter.py (настройка bots_only=1).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from radar.services.quick_filter import (
    CAT_AI,
    CAT_AUTO,
    CAT_BOTS,
    CAT_DESIGN,
    CAT_IMG,
    CAT_SITE,
    CAT_VIDEO,
    _is_metabox,
    _tags,
    quick_order_check,
)

BUCKET_A, BUCKET_B, BUCKET_C = "A", "B", "C"

# Узкое ограничение «только IT-разработка» снято: для всех каналов работает фильтр быстрых онлайн-заказов.
IT_DEV_ONLY = False

BUCKET_LABELS = {BUCKET_A: "🟢 Быстрый заказ", BUCKET_B: "🔵 Агентам"}


@dataclass(slots=True)
class BucketDecision:
    bucket: str  # A | B | C
    category: str | None
    reason: str

    @property
    def send(self) -> bool:
        return self.bucket in (BUCKET_A, BUCKET_B)


def classify_bucket(text: str, channel: str | None = None) -> BucketDecision:
    ok, category, reason = quick_order_check(text, channel)
    if ok:
        return BucketDecision(BUCKET_A, category, reason)
    return BucketDecision(BUCKET_C, None, reason)


def is_you_tone(text: str) -> bool:
    """Заказчик пишет на «ты» — тогда и отклик на «ты»."""
    return bool(re.search(r"(?<![а-яё])(ты|тебе|тебя|твой|твоя|твои|твоё|напиши|пиши)(?![а-яё])", (text or "").lower()))


__all__ = [
    "BUCKET_A",
    "BUCKET_B",
    "BUCKET_C",
    "BUCKET_LABELS",
    "IT_DEV_ONLY",
    "CAT_AI",
    "CAT_AUTO",
    "CAT_BOTS",
    "CAT_DESIGN",
    "CAT_IMG",
    "CAT_SITE",
    "CAT_VIDEO",
    "BucketDecision",
    "classify_bucket",
    "is_you_tone",
    "_is_metabox",
    "_tags",
]
