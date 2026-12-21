"""GigaChat через официальный SDK gigachat (ключ только из env GIGACHAT_CREDENTIALS)."""

from __future__ import annotations

import logging
from pathlib import Path

from radar.llm.base import LLMProvider

log = logging.getLogger(__name__)

AISTUDIO_BASE_URL = "https://api.aistudio.giga.chat/v1"
AISTUDIO_MODEL_FALLBACKS = ("GigaChat-2", "GigaChat", "GigaChat-2-Lite", "GigaChat-2-Pro", "GigaChat-2-Max")


class GigaChatProvider(LLMProvider):
    name = "gigachat"

    def __init__(
        self,
        credentials: str,
        *,
        scope: str = "GIGACHAT_API_PERS",
        model: str = "GigaChat-2",
        timeout: float = 40.0,
        ca_bundle: Path | None = None,
        verify_ssl: bool = True,
    ):
        self._model = model
        self._aisk = credentials.startswith("aisk_")
        if self._aisk:
            # GigaPlatform AI Studio: OpenAI-совместимый API, ключ через Bearer, стандартный TLS (проверено curl).
            import httpx

            self._models = [model] + [m for m in AISTUDIO_MODEL_FALLBACKS if m != model]
            self._http = httpx.AsyncClient(
                base_url=AISTUDIO_BASE_URL,
                timeout=timeout,
                verify=verify_ssl,
                headers={"Authorization": f"Bearer {credentials}"},
            )
            self._client = None
            return
        from gigachat import GigaChat

        kwargs: dict = dict(credentials=credentials, scope=scope, model=model, timeout=timeout)
        if not verify_ssl:
            log.warning("Проверка сертификата GigaChat выключена (GIGACHAT_VERIFY_SSL=0)")
            kwargs["verify_ssl_certs"] = False
        elif ca_bundle and Path(ca_bundle).exists():
            # Сертификат GigaChat выдан НУЦ Минцифры, его нет в стандартном наборе CA.
            kwargs["verify_ssl_certs"] = True
            kwargs["ca_bundle_file"] = str(ca_bundle)
        else:
            log.warning("Файл корневого сертификата Минцифры не найден (%s) — проверка SSL может не пройти", ca_bundle)
        self._client = GigaChat(**kwargs)
        self._model = model

    async def complete(self, system: str, user: str, max_tokens: int) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if self._aisk:
            return await self._complete_aistudio(messages, max_tokens)
        from gigachat.models import Chat

        # gigachat==0.2.4: Chat ждёт Messages/словари, а не ChatMessage (иначе ValidationError).
        payload = Chat(model=self._model, messages=messages, temperature=0.1, max_tokens=max_tokens)
        resp = await self._client.achat(payload)
        return resp.choices[0].message.content or ""

    async def _complete_aistudio(self, messages: list[dict], max_tokens: int) -> str:
        last = ""
        for model in list(self._models):
            r = await self._http.post(
                "/chat/completions",
                json={"model": model, "messages": messages, "temperature": 0.1, "max_tokens": max_tokens},
            )
            if r.status_code in (400, 404) and "model" in r.text.lower():
                last = f"{r.status_code}: {r.text[:200]}"
                log.warning("AI Studio не принял модель %s, пробую следующую", model)
                continue
            r.raise_for_status()
            if model != self._models[0]:
                self._models.remove(model)
                self._models.insert(0, model)  # запоминаем рабочую модель
            return r.json()["choices"][0]["message"]["content"] or ""
        raise RuntimeError(f"AI Studio: ни одна модель не подошла ({last})")

    async def aclose(self) -> None:
        if self._aisk:
            await self._http.aclose()
            return
        close = getattr(self._client, "aclose", None)
        if close:
            await close()
