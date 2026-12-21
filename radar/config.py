"""Настройки из переменных окружения (12-factor). Секреты в коде не хранятся."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Telegram ---
    telegram_token: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN")
    )
    owner_chat_id: int | None = None

    # --- Хранилище и каналы ---
    # DATA_DIR — каталог для постоянных данных (на FadeHost: /data/storage). DB_PATH, если задан, главнее.
    data_dir: Path = BASE_DIR / "data"
    db_path: Path | None = None
    channels_file: Path = BASE_DIR / "channels.txt"

    # --- Опрос каналов ---
    poll_interval_sec: int = Field(default=300, ge=30)  # раз в 5 минут
    channel_delay_sec: float = Field(default=1.5, ge=0)  # пауза между каналами (49 каналов укладываются в <150с)
    http_timeout_sec: float = Field(default=20.0, gt=0)  # полный дедлайн одного HTTP-запроса
    http_retries: int = Field(default=2, ge=0, le=5)
    channel_timeout_sec: float = Field(default=90.0, gt=0)  # дедлайн обработки одного канала
    cycle_timeout_sec: float = Field(default=600.0, gt=0)  # дедлайн всего цикла
    watchdog_sec: float = Field(default=720.0, gt=0)  # нет завершённого цикла — выход, автоперезапуск
    telegram_send_timeout_sec: float = Field(default=30.0, gt=0)
    max_post_age_hours: float = Field(default=48.0, gt=0)  # старше — не присылаем
    initial_backfill_hours: float = Field(default=6.0, ge=0)  # новый канал: берём посты не старше N ч
    max_backlog_cards: int = Field(default=8, ge=1)  # после /start прислать не больше N накопленных

    # --- Кнопки и лимиты ---
    snooze_hours: float = Field(default=3.0, gt=0)  # «Позже» → повтор через 3 ч
    snooze_check_sec: int = Field(default=60, ge=5)
    max_cards_per_cycle: int = Field(default=10, ge=1)

    # --- LLM ---
    llm_provider: Literal["auto", "gigachat", "openai", "none"] = "auto"
    gigachat_credentials: SecretStr | None = None
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_model: str = "GigaChat-2"
    gigachat_ca_bundle: Path = BASE_DIR / "certs" / "russian_trusted_root_ca.pem"
    gigachat_verify_ssl: bool = True

    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None

    llm_timeout_sec: float = Field(default=40.0, gt=0)
    llm_retries: int = Field(default=2, ge=0, le=5)
    llm_max_tokens: int = Field(default=500, ge=50)
    llm_max_calls_per_hour: int = Field(default=120, ge=0)
    llm_min_confidence: float = Field(default=0.5, ge=0, le=1)

    timezone: str = "Europe/Moscow"
    log_level: str = "INFO"

    @model_validator(mode="after")
    def _default_db_path(self) -> Settings:
        if self.db_path is None:
            self.db_path = self.data_dir / "radar.db"
        return self

    @field_validator("owner_chat_id", "db_path", mode="before")
    @classmethod
    def _empty_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator(
        "telegram_token",
        "gigachat_credentials",
        "llm_base_url",
        "llm_api_key",
        "llm_model",
        mode="before",
    )
    @classmethod
    def _blank_secret_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    def resolve_llm_provider(self) -> str:
        """Какой LLM реально доступен: gigachat | openai | none (только ключевые слова)."""
        if self.llm_provider == "none":
            return "none"
        if self.llm_provider in ("auto", "gigachat") and self.gigachat_credentials:
            return "gigachat"
        if self.llm_provider in ("auto", "openai") and self.llm_base_url and self.llm_api_key and self.llm_model:
            return "openai"
        return "none"
