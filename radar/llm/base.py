"""Интерфейс LLM-провайдера, разбор JSON-ответа, лимит вызовов в час."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from abc import ABC, abstractmethod
from collections import deque

from radar.llm.prompts import SYSTEM_PROMPT, build_user_message
from radar.models import LLMVerdict

log = logging.getLogger(__name__)


class LLMError(Exception):
    pass


class LLMRateLimited(LLMError):
    pass


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def complete(self, system: str, user: str, max_tokens: int) -> str:
        """Вернуть текст ответа модели."""

    async def aclose(self) -> None:
        return None


class HourlyLimiter:
    """Скользящее окно: не больше `limit` вызовов за 3600 секунд."""

    def __init__(self, limit: int):
        self.limit = limit
        self._calls: deque[float] = deque()

    def allow(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        while self._calls and now - self._calls[0] >= 3600:
            self._calls.popleft()
        if self.limit <= 0 or len(self._calls) >= self.limit:
            return False
        self._calls.append(now)
        return True


_JSON_OBJ_RE = re.compile(r"\{.*\}", re.S)


def parse_verdict(raw: str) -> LLMVerdict:
    """Достаёт JSON из ответа модели (терпит ```json …``` и текст вокруг). Бросает ValueError."""
    if not raw or not raw.strip():
        raise ValueError("пустой ответ модели")
    s = raw.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    candidates = [s]
    m = _JSON_OBJ_RE.search(s)
    if m and m.group(0) != s:
        candidates.append(m.group(0))
    last_err: Exception | None = None
    for c in candidates:
        try:
            data = json.loads(c)
        except json.JSONDecodeError as e:
            last_err = e
            continue
        if isinstance(data, list) and data and isinstance(data[0], dict):
            data = data[0]
        if not isinstance(data, dict):
            last_err = ValueError("JSON не объект")
            continue
        try:
            return LLMVerdict.model_validate(data)
        except Exception as e:  # pydantic ValidationError
            last_err = e
    raise ValueError(f"не удалось разобрать JSON ответа модели: {last_err}")


class LLMClassifier:
    """Вызывает провайдера с ретраями и таймаутом, возвращает LLMVerdict."""

    def __init__(
        self,
        provider: LLMProvider,
        *,
        timeout: float = 40.0,
        retries: int = 2,
        max_tokens: int = 500,
        max_calls_per_hour: int = 120,
        storage=None,
    ):
        self.provider = provider
        self.timeout = timeout
        self.retries = retries
        self.max_tokens = max_tokens
        self.limiter = HourlyLimiter(max_calls_per_hour)
        self.storage = storage

    @property
    def name(self) -> str:
        return self.provider.name

    async def classify(self, post_text: str, channel: str | None = None) -> LLMVerdict:
        if not self.limiter.allow():
            raise LLMRateLimited("достигнут лимит вызовов LLM в час")
        user = build_user_message(post_text, channel)
        last_err: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                raw = await asyncio.wait_for(
                    self.provider.complete(SYSTEM_PROMPT, user, self.max_tokens), timeout=self.timeout
                )
                verdict = parse_verdict(raw)
                if self.storage:
                    await self.storage.log_llm_call(self.name, True)
                return verdict
            except LLMRateLimited:
                raise
            except Exception as e:  # таймаут, сеть, битый JSON
                last_err = e
                if self.storage:
                    await self.storage.log_llm_call(self.name, False)
                log.warning(
                    "LLM %s: попытка %d/%d не удалась: %s",
                    self.name,
                    attempt + 1,
                    self.retries + 1,
                    type(e).__name__ + ": " + str(e)[:200],
                )
                if attempt < self.retries:
                    await asyncio.sleep(min(2**attempt, 8))
        raise LLMError(f"LLM не ответил корректно: {last_err}")

    async def aclose(self) -> None:
        await self.provider.aclose()
