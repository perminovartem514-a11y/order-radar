"""Классификатор быстрых разовых онлайн-заказов (единый для всех каналов, включая MetaBox).

Корзины (для совместимости со схемой БД и карточками):
  - A («🟢 Быстрый заказ») — быстрый разовый онлайн-заказ (боты, скрипты/автоматизация, ИИ-агенты,
    сайты/лендинги, дизайн/карточки/презентации, ИИ-картинки, видео/монтаж/Reels, музыка/звук/озвучка,
    тексты/сценарии, разовый SMM/креативы и др.)
  - B («🔵 Агентам») — зарезервировано для совместимости со старыми карточками в БД
  - C — не присылаем (графики, постоянка/штат, постоянное ведение SMM, офлайн, резюме, спам/биржи).

Режим «только Telegram-боты» остаётся в radar/services/bots_filter.py (настройка bots_only=1).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from radar.services.quick_filter import (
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
    _is_metabox,
    _tags,
    quick_order_check,
)

BUCKET_A, BUCKET_B, BUCKET_C = "A", "B", "C"

# Узкое ограничение «только IT-разработка» снято: для всех каналов работает широкий фильтр быстрых разовых онлайн-заказов.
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
    "CAT_AUDIO",
    "CAT_AUTO",
    "CAT_BOTS",
    "CAT_DESIGN",
    "CAT_IMG",
    "CAT_OTHER",
    "CAT_SITE",
    "CAT_SMM",
    "CAT_TEXT",
    "CAT_VIDEO",
    "BucketDecision",
    "classify_bucket",
    "is_you_tone",
    "_is_metabox",
    "_tags",
]
