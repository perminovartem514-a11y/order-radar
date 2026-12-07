"""Кто владелец бота: OWNER_CHAT_ID из env или первый, кто написал /start в личке (сохраняется в БД)."""

from __future__ import annotations

import logging

from radar.storage.db import Storage

log = logging.getLogger(__name__)


class OwnerService:
    def __init__(self, storage: Storage, env_owner: int | None):
        self.storage = storage
        self.env_owner = env_owner

    async def get(self) -> int | None:
        return self.env_owner if self.env_owner is not None else await self.storage.get_owner()

    async def is_owner(self, user_id: int) -> bool:
        owner = await self.get()
        return owner is not None and owner == user_id

    async def claim(self, user_id: int) -> bool:
        """Назначить владельца, если его ещё нет. True — назначен сейчас."""
        if await self.get() is not None:
            return False
        claimed = await self.storage.claim_owner(user_id)
        if claimed:
            log.warning("Владелец бота назначен по первому /start: user_id=%s", user_id)
        return claimed
