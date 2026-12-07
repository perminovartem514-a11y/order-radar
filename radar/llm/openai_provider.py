"""Любой OpenAI-совместимый API (/chat/completions) через httpx."""

from __future__ import annotations

import httpx

from radar.llm.base import LLMError, LLMProvider


class OpenAICompatProvider(LLMProvider):
    name = "openai"

    def __init__(
        self, base_url: str, api_key: str, model: str, *, timeout: float = 40.0, client: httpx.AsyncClient | None = None
    ):
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def complete(self, system: str, user: str, max_tokens: int) -> str:
        url = self.base_url if self.base_url.endswith("/chat/completions") else f"{self.base_url}/chat/completions"
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.1,
            "max_tokens": max_tokens,
        }
        resp = await self._client.post(url, json=body, headers={"Authorization": f"Bearer {self._api_key}"})
        if resp.status_code >= 400:
            raise LLMError(f"HTTP {resp.status_code} от LLM API")
        data = resp.json()
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError(f"неожиданный формат ответа LLM API: {e}") from e

    async def aclose(self) -> None:
        await self._client.aclose()
