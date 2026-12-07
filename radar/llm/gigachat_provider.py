"""GigaChat через официальный SDK gigachat (ключ только из env GIGACHAT_CREDENTIALS)."""

from __future__ import annotations

import logging
from pathlib import Path

from radar.llm.base import LLMProvider

log = logging.getLogger(__name__)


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
        from gigachat.models import Chat, ChatMessage

        payload = Chat(
            model=self._model,
            messages=[ChatMessage(role="system", content=system), ChatMessage(role="user", content=user)],
            temperature=0.1,
            max_tokens=max_tokens,
        )
        resp = await self._client.achat(payload)
        return resp.choices[0].message.content or ""

    async def aclose(self) -> None:
        close = getattr(self._client, "aclose", None)
        if close:
            await close()
