"""Доменные модели (не зависят от Telegram и HTTP)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Status = Literal[
    "new",  # только увидели, ещё не обработали
    "filtered",  # отсеян предфильтром (не заказ)
    "rejected",  # LLM/оценка: не подходит
    "pending",  # подходит, ждёт отправки владельцу
    "sent",  # карточка отправлена, ждёт решения
    "taken",  # «Взять»
    "snoozed",  # «Позже»
    "cancelled",  # «Отмена»
    "expired",  # слишком старый пост
]


@dataclass(slots=True)
class ChannelPost:
    channel: str  # username канала в нижнем регистре
    post_id: int
    text: str
    posted_at: datetime | None  # aware UTC
    url: str
    channel_title: str | None = None
    has_media: bool = False
    links: list[str] = field(default_factory=list)  # href из текста поста

    @property
    def key(self) -> tuple[str, int]:
        return (self.channel, self.post_id)


class LLMVerdict(BaseModel):
    """Ответ нейросети по одному посту."""

    is_order: bool = False
    can_agent_do_alone: bool = False
    category: str = "другое"
    summary: str = ""
    budget: str | None = None
    deadline: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    @field_validator("is_order", "can_agent_do_alone", mode="before")
    @classmethod
    def _bool(cls, v):
        if isinstance(v, str):
            return v.strip().lower() in {"true", "yes", "да", "1"}
        return bool(v)

    @field_validator("confidence", mode="before")
    @classmethod
    def _conf(cls, v):
        if v is None or v == "":
            return 0.0
        if isinstance(v, str):
            v = v.strip().replace(",", ".").rstrip("%")
            try:
                v = float(v)
            except ValueError:
                return 0.0
        try:
            v = float(v)
        except (TypeError, ValueError):
            return 0.0
        if v > 1.0:  # модель ответила в процентах
            v = v / 100.0
        return max(0.0, min(1.0, v))

    @field_validator("category", "summary", mode="before")
    @classmethod
    def _str(cls, v):
        return "" if v is None else str(v).strip()

    @field_validator("budget", "deadline", mode="before")
    @classmethod
    def _opt_str(cls, v):
        if v is None:
            return None
        s = str(v).strip()
        if s.lower() in {"", "null", "none", "нет", "не указан", "не указано", "не указана", "-", "—"}:
            return None
        return s[:200]


@dataclass(slots=True)
class PrefilterResult:
    passed: bool
    reason: str
    score: int = 0
    category: str | None = None
    matched: list[str] = field(default_factory=list)
