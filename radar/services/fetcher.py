"""Загрузка публичной веб-ленты канала t.me/s/<channel> (без логина и userbot)."""

from __future__ import annotations

import asyncio
import contextlib
import logging

import httpx

from radar.models import ChannelPost
from radar.services.parser import page_is_channel_preview, parse_channel_page

log = logging.getLogger(__name__)
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


class FetchError(Exception):
    pass


def _httpx_timeout(total: float) -> httpx.Timeout:
    """Таймауты фаз httpx + короткий connect/pool. Полный дедлайн задаёт asyncio.timeout."""
    connect = min(10.0, total)
    return httpx.Timeout(connect=connect, read=total, write=total, pool=connect)


class ChannelFetcher:
    def __init__(self, timeout: float = 20.0, retries: int = 2, client: httpx.AsyncClient | None = None):
        self.timeout = timeout
        self.retries = retries
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=_httpx_timeout(timeout),
            follow_redirects=True,
            headers={"User-Agent": UA, "Accept-Language": "ru,en;q=0.8"},
        )

    def _new_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=_httpx_timeout(self.timeout),
            follow_redirects=True,
            headers={"User-Agent": UA, "Accept-Language": "ru,en;q=0.8"},
        )

    async def fetch(self, channel: str) -> tuple[list[ChannelPost], str | None]:
        url = f"https://t.me/s/{channel}"
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                try:
                    async with asyncio.timeout(self.timeout):
                        resp = await self._client.get(url)
                except TimeoutError as e:
                    raise FetchError("таймаут запроса") from e
                if resp.status_code == 429:
                    wait = min(int(resp.headers.get("Retry-After", "30") or 30), 120)
                    raise FetchError(f"429, ждать {wait}с")
                if resp.status_code >= 500:
                    raise FetchError(f"HTTP {resp.status_code}")
                if resp.status_code != 200:
                    raise FetchError(f"HTTP {resp.status_code}")
                if not page_is_channel_preview(resp.text):
                    raise FetchError("нет публичной ленты")
                return parse_channel_page(resp.text, channel)
            except (httpx.HTTPError, FetchError) as e:
                last = e
                if isinstance(e, FetchError) and "нет публичной ленты" in str(e):
                    break
                if attempt < self.retries:
                    await asyncio.sleep(2**attempt * 2)
        raise FetchError(f"@{channel}: {type(last).__name__}: {last}")

    async def reset(self) -> None:
        """Пересоздать клиент после зависшего запроса (если клиент наш)."""
        if not self._owns_client:
            return
        with contextlib.suppress(Exception):
            await self._client.aclose()
        self._client = self._new_client()

    async def aclose(self) -> None:
        await self._client.aclose()
