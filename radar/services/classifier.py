"""Решение «присылать или нет»: нейросеть (если ключ есть) с откатом на ключевые слова."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from radar.llm.base import LLMClassifier, LLMError
from radar.services.bots_filter import BOTS_ONLY_VACANCY_PATTERNS, is_soft_prefilter_fail, is_telegram_bot_order
from radar.services.buckets import classify_bucket
from radar.services.prefilter import (
    _find,
    extract_budget,
    extract_deadline,
    prefilter,
    strict_keyword_check,
    strip_channel_footer,
)

log = logging.getLogger(__name__)

CATEGORY_LABELS = {
    "Telegram-бот": "Telegram-бот",
    "Сайт/лендинг": "сайт / лендинг",
    "Скрипты/автоматизация": "автоматизация",
    "Изображения/дизайн": "дизайн / картинки",
    "Тексты": "тексты",
    "ИИ-контент": "ИИ-контент (видео / фото)",
    "Видео": "видео / монтаж",
    "Презентации": "презентация",
    "Таблицы": "таблицы",
}


WHY_BY_CATEGORY = {
    "Telegram-бот": "Бот — напишу и запущу сам",
    "Сайт/лендинг": "Сайт или лендинг — сверстаю и соберу сам",
    "Скрипты/автоматизация": "Скрипт или автоматизация — чистый код",
    "Изображения/дизайн": "Графика — сгенерирую и доведу сам",
    "Тексты": "Текст — напишу сам",
    "Видео": "Видео или монтаж — берёшь сам или с нейросетями",
    "ИИ-контент": "ИИ-видео или фото — сгенерирую нейросетями сам",
    "Презентации": "Презентация — соберу сам",
    "Таблицы": "Таблицы — сделаю сам",
}


@dataclass(slots=True)
class Decision:
    send: bool
    stage: str  # prefilter | llm | keywords
    reason: str  # для карточки («почему подходит») или почему отсеян
    category: str | None = None
    summary: str | None = None
    budget: str | None = None
    deadline: str | None = None
    llm_verdict: dict | None = None
    bucket: str | None = None  # A | B | C (трёхкорзинная схема)


class OrderClassifier:
    def __init__(self, llm: LLMClassifier | None, min_confidence: float = 0.5):
        self.llm = llm
        self.min_confidence = min_confidence

    @property
    def mode(self) -> str:
        return self.llm.name if self.llm else "keywords"

    async def decide_bucket(self, text: str, channel: str | None = None) -> Decision:
        """Трёхкорзинная схема: ключевые слова (быстро, без сети). C — не присылаем, только логируем."""
        d = classify_bucket(text, channel)
        budget, deadline = extract_budget(text), extract_deadline(text)
        return Decision(
            d.send, "keywords" if d.send else "prefilter", d.reason,
            category=d.category, budget=budget if d.send else None, deadline=deadline if d.send else None,
            bucket=d.bucket,
        )  # fmt: skip

    async def decide(self, text: str, channel: str | None = None, *, bots_only: bool = False) -> Decision:
        pre = prefilter(text)
        budget, deadline = extract_budget(text), extract_deadline(text)
        if bots_only:
            return await self._decide_bots_only(text, channel, pre, budget, deadline)
        if not pre.passed:
            return Decision(False, "prefilter", pre.reason)
        category = CATEGORY_LABELS.get(pre.category or "", pre.category)
        if self.llm is not None:
            try:
                v = await self.llm.classify(text, channel)
                ok = v.is_order and v.can_agent_do_alone and v.confidence >= self.min_confidence
                why = f"ИИ: {v.category or category}, уверенность {round(v.confidence * 100)}%"
                return Decision(
                    ok,
                    "llm",
                    why if ok else f"ИИ отклонил ({why})",
                    category=v.category or category,
                    summary=v.summary or None,
                    budget=v.budget or budget,
                    deadline=v.deadline or deadline,
                    llm_verdict=v.model_dump(),
                )
            except LLMError as e:  # включая лимит в час — падаем на ключевые слова
                log.warning("LLM недоступен, использую ключевые слова: %s", str(e)[:150])
        ok, why = strict_keyword_check(text, pre)
        if ok:
            why = WHY_BY_CATEGORY.get(pre.category or "", f"Тема «{category}»")
        return Decision(ok, "keywords", why, category=category, budget=budget, deadline=deadline)

    async def _decide_bots_only(
        self,
        text: str,
        channel: str | None,
        pre,
        budget: str | None,
        deadline: str | None,
    ) -> Decision:
        bot_ok, bot_why = is_telegram_bot_order(text)
        if not pre.passed and not (bot_ok and is_soft_prefilter_fail(pre.reason)):
            return Decision(False, "prefilter", pre.reason)
        vacancy = _find(BOTS_ONLY_VACANCY_PATTERNS, strip_channel_footer(text))
        if vacancy:
            return Decision(False, "keywords", f"похоже на вакансию в штат: {vacancy[0]}")
        if not bot_ok:
            return Decision(False, "prefilter", bot_why)
        category = "Telegram-бот"
        why_ok = WHY_BY_CATEGORY["Telegram-бот"]
        if self.llm is not None:
            try:
                v = await self.llm.classify(text, channel)
                ok = v.is_order and v.confidence >= self.min_confidence
                why = f"ИИ: {v.category or category}, уверенность {round(v.confidence * 100)}%"
                return Decision(
                    ok,
                    "llm",
                    why_ok if ok else f"ИИ отклонил ({why})",
                    category=category,
                    summary=v.summary or None,
                    budget=v.budget or budget,
                    deadline=v.deadline or deadline,
                    llm_verdict=v.model_dump(),
                )
            except LLMError as e:
                log.warning("LLM недоступен, использую ключевые слова: %s", str(e)[:150])
        return Decision(True, "keywords", why_ok, category=category, budget=budget, deadline=deadline)
