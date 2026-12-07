"""Таймауты исходящих запросов, цикл переживает сбои, сторожок завершает процесс."""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from radar.services.classifier import OrderClassifier
from radar.services.fetcher import ChannelFetcher, FetchError
from radar.services.owner import OwnerService
from radar.services.radar import CycleWatchdog, RadarService, poll_loop, watchdog_loop
from tests.conftest import make_post
from tests.test_cards_radar import FakeFetcher


class HangTransport(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(60)
        return httpx.Response(200, text="ok")


async def test_fetch_total_timeout_does_not_hang():
    client = httpx.AsyncClient(transport=HangTransport())
    fetcher = ChannelFetcher(timeout=0.2, retries=0, client=client)
    t0 = time.monotonic()
    with pytest.raises(FetchError, match="таймаут"):
        await fetcher.fetch("anychan")
    assert time.monotonic() - t0 < 1.5
    await client.aclose()


async def test_fetch_retries_then_fails_on_timeout():
    client = httpx.AsyncClient(transport=HangTransport())
    fetcher = ChannelFetcher(timeout=0.15, retries=1, client=client)
    t0 = time.monotonic()
    with pytest.raises(FetchError):
        await fetcher.fetch("anychan")
    elapsed = time.monotonic() - t0
    # две попытки по 0.15 и пауза 2 с между ними
    assert 2.0 <= elapsed < 4.0
    await client.aclose()


class FlakyFetcher:
    def __init__(self):
        self.calls = 0

    async def fetch(self, channel: str):
        self.calls += 1
        if channel == "hang":
            await asyncio.sleep(60)
            return [], None
        if channel == "boom":
            raise RuntimeError("всё сломалось")
        return [make_post(10 + self.calls, channel=channel)], "Ok"

    async def aclose(self):
        pass

    async def reset(self):
        self.reset_calls = getattr(self, "reset_calls", 0) + 1


async def test_cycle_survives_channel_timeout_and_exception(storage):
    fetcher = FlakyFetcher()
    radar = RadarService(
        storage=storage,
        fetcher=fetcher,
        classifier=OrderClassifier(None),
        owner=OwnerService(storage, None),
        channels=["hang", "boom", "testchan"],
        channel_delay_sec=0,
        channel_timeout_sec=0.2,
    )
    t0 = time.monotonic()
    stats = await radar.run_cycle()
    assert time.monotonic() - t0 < 2.0
    assert "hang" in stats.channels_failed
    assert "boom" in stats.channels_failed
    assert stats.channels_ok == 1
    assert stats.posts_new == 1
    assert await storage.get_setting("last_cycle_at")  # цикл всё равно завершился


class CountingRadar:
    def __init__(self, fetcher=None):
        self.calls = 0
        self.fetcher = fetcher or FakeFetcher([])

    async def run_cycle(self):
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("boom")
        if self.calls == 2:
            await asyncio.sleep(10)
        return None


async def test_poll_loop_survives_exception_and_timeout():
    radar = CountingRadar()
    wd = CycleWatchdog(timeout_sec=30)
    task = asyncio.create_task(poll_loop(radar, 0.02, cycle_timeout=0.05, watchdog=wd))
    try:
        await asyncio.sleep(0.35)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert radar.calls >= 3
    assert not wd.stalled()  # после успешного цикла сторожок сброшен


async def test_watchdog_exits_when_cycle_stalled():
    wd = CycleWatchdog(timeout_sec=0.05)

    def _exit(code: int) -> None:
        raise SystemExit(code)

    with pytest.raises(SystemExit) as ei:
        await watchdog_loop(wd, check_every=0.02, exit_func=_exit)
    assert ei.value.code == 1


async def test_hanging_deliver_is_requeued(storage):
    async def hang_deliver(chat_id, row, state):
        await asyncio.sleep(60)
        return 1

    await storage.claim_owner(1)
    radar = RadarService(
        storage=storage,
        fetcher=FakeFetcher([make_post(1)]),
        classifier=OrderClassifier(None),
        owner=OwnerService(storage, None),
        channels=["testchan"],
        deliver=hang_deliver,
        channel_delay_sec=0,
    )

    async def run():
        async with asyncio.timeout(0.2):
            await radar.run_cycle()

    with pytest.raises(TimeoutError):
        await run()
    # карточка не должна зависнуть в sent навсегда: либо ещё pending (цикл прерван до deliver),
    # либо вернули в pending, либо цикл не успел до deliver.
    counts = await storage.count_by_status()
    assert counts.get("sent", 0) == 0


# ---------- сторож в потоке (пауза ВМ / зависший цикл) ----------
from radar.services.lock import AlreadyRunning, acquire_single_instance  # noqa: E402
from radar.services.watchdog import ThreadWatchdog  # noqa: E402


def test_watchdog_detects_clock_jump_and_stall():
    t = [1000.0]
    wd = ThreadWatchdog(timeout_sec=720, check_every=10, jump_sec=45, wall=lambda: t[0])
    assert wd.check(1000.0, 1010.0) is None  # нормальный тик
    assert "стоял" in wd.check(1010.0, 1010.0 + 740)  # бокс «спал» 12 минут
    wd.mark()
    t[0] = 1000.0 + 800
    assert "нет завершённого цикла" in wd.check(t[0] - 10, t[0])  # цикл не завершался дольше лимита


def test_watchdog_thread_hard_exits():
    codes = []
    t = [0.0]
    wd = ThreadWatchdog(timeout_sec=1, check_every=0.02, exit_func=codes.append, wall=lambda: t[0])
    wd.start()
    t[0] = 5.0  # «часы ушли вперёд»
    wd.join(timeout=2)
    assert codes == [1] and not wd.is_alive()


def test_watchdog_thread_works_while_event_loop_blocked():
    """Главное отличие от сторожа на asyncio: сработает, даже когда цикл событий заблокирован."""
    codes = []
    wd = ThreadWatchdog(timeout_sec=0.1, check_every=0.02, exit_func=codes.append)
    wd.start()
    time.sleep(0.4)  # синхронная блокировка «цикла» без единого await и без mark()
    wd.join(timeout=1)
    assert codes == [1]


def test_single_instance_lock(tmp_path):
    p = tmp_path / "radar.lock"
    fd = acquire_single_instance(p)
    with pytest.raises(AlreadyRunning):
        acquire_single_instance(p)
    import os

    os.close(fd)
    os.close(acquire_single_instance(p))  # после освобождения можно снова
