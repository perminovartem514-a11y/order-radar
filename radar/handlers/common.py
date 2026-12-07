"""Общие помощники обработчиков."""

from __future__ import annotations

import logging

from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.types import CallbackQuery

log = logging.getLogger(__name__)


async def safe_answer(callback: CallbackQuery, text: str | None = None, **kw) -> bool:
    """answer без исключений: «query is too old» (Telegram даёт ~15 с) не должен отменять само действие."""
    try:
        await callback.answer(text, **kw)
        return True
    except (TelegramBadRequest, TelegramNetworkError) as e:
        log.warning("callback.answer не удался (действие выполняется дальше): %s", str(e)[:100])
        return False
