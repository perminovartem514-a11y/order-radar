"""Доступ только владельцу. Первый /start в личке назначает владельца, если OWNER_CHAT_ID не задан."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from radar.services.owner import OwnerService
from radar.texts import ru

log = logging.getLogger(__name__)


def _is_start(message: Message) -> bool:
    return bool(message.text) and message.text.split()[0].split("@")[0] == "/start"


class OwnerOnlyMiddleware(BaseMiddleware):
    def __init__(self, owner: OwnerService):
        self.owner = owner

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is None:
            return None
        if await self.owner.is_owner(user.id):
            return await handler(event, data)
        if isinstance(event, Message):
            if event.chat.type != "private":
                return None  # в группах молчим
            if await self.owner.get() is None and _is_start(event):
                data["new_owner"] = await self.owner.claim(user.id)
                if data["new_owner"]:
                    return await handler(event, data)
            if await self.owner.is_owner(user.id):  # гонка: параллельный /start того же человека уже назначил
                return await handler(event, data)
            log.info("Отказ в доступе: user_id=%s", user.id)
            await event.answer(ru.NOT_OWNER)
            return None
        if isinstance(event, CallbackQuery):
            await event.answer(ru.NOT_OWNER, show_alert=True)
            return None
        return None
