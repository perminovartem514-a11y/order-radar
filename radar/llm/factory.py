from __future__ import annotations

import logging

from radar.config import Settings
from radar.llm.base import LLMClassifier

log = logging.getLogger(__name__)


def build_classifier(settings: Settings, storage=None) -> LLMClassifier | None:
    provider_name = settings.resolve_llm_provider()
    if provider_name == "gigachat":
        from radar.llm.gigachat_provider import GigaChatProvider

        provider = GigaChatProvider(
            settings.gigachat_credentials.get_secret_value(),
            scope=settings.gigachat_scope,
            model=settings.gigachat_model,
            timeout=settings.llm_timeout_sec,
            ca_bundle=settings.gigachat_ca_bundle,
            verify_ssl=settings.gigachat_verify_ssl,
        )
    elif provider_name == "openai":
        from radar.llm.openai_provider import OpenAICompatProvider

        provider = OpenAICompatProvider(
            settings.llm_base_url,
            settings.llm_api_key.get_secret_value(),
            settings.llm_model,
            timeout=settings.llm_timeout_sec,
        )
    else:
        log.warning(
            "LLM не настроен (нет GIGACHAT_CREDENTIALS или LLM_BASE_URL/LLM_API_KEY/LLM_MODEL) — "
            "работаю в режиме ТОЛЬКО ПО КЛЮЧЕВЫМ СЛОВАМ: фильтр грубее, возможны лишние карточки."
        )
        return None
    log.info("LLM-провайдер: %s", provider_name)
    return LLMClassifier(
        provider,
        timeout=settings.llm_timeout_sec,
        retries=settings.llm_retries,
        max_tokens=settings.llm_max_tokens,
        max_calls_per_hour=settings.llm_max_calls_per_hour,
        storage=storage,
    )
