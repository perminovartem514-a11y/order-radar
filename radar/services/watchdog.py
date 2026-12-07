"""Сторож в ОТДЕЛЬНОМ потоке: не зависит от asyncio-цикла и от его монотонных часов.

Почему так. 05.12.2026 процесс «зависал» на ~12 минут, при этом сторож на asyncio молчал: бокс (виртуальная
машина) ставят на паузу/форкают (в dmesg «crng reseeded due to virtual machine fork»), монотонные часы на паузе
стоят, поэтому asyncio.sleep и сторож на monotonic «не замечают» пропущенное время, а открытые соединения с
Telegram после пробуждения мёртвые. Этот сторож меряет НАСТЕННЫМИ часами (time.time) и жёстко завершает процесс
(os._exit) — run_forever.sh поднимает его заново со свежими соединениями.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)


class ThreadWatchdog(threading.Thread):
    def __init__(
        self,
        timeout_sec: float,
        *,
        check_every: float = 10.0,
        jump_sec: float = 45.0,
        exit_func: Callable[[int], Any] = os._exit,
        wall: Callable[[], float] = time.time,
    ):
        super().__init__(name="radar-watchdog", daemon=True)
        self.timeout_sec = timeout_sec
        self.check_every = check_every
        self.jump_sec = jump_sec
        self.exit_func = exit_func
        self._wall = wall
        self._last_beat = wall()
        self._halt = threading.Event()

    # совместимо с CycleWatchdog.mark(): вызывается после каждого завершённого цикла
    def mark(self) -> None:
        self._last_beat = self._wall()

    def stop(self) -> None:
        self._halt.set()

    def check(self, prev_tick: float, now: float) -> str | None:
        """Причина для жёсткого перезапуска или None. Чистая функция — удобно тестировать."""
        gap = now - prev_tick
        if gap > self.check_every + self.jump_sec:
            return f"процесс/бокс стоял {gap:.0f} с (пауза ВМ или блокировка) — соединения устарели"
        idle = now - self._last_beat
        if idle > self.timeout_sec:
            return f"нет завершённого цикла радара {idle:.0f} с (лимит {self.timeout_sec:.0f} с)"
        return None

    def run(self) -> None:
        prev = self._wall()
        while not self._halt.wait(self.check_every):
            now = self._wall()
            reason = self.check(prev, now)
            prev = now
            if reason:
                log.error("Сторожок: %s — жёсткий перезапуск процесса", reason)
                for h in logging.getLogger().handlers:
                    try:
                        h.flush()
                    except Exception:  # noqa: BLE001
                        pass
                self.exit_func(1)
                return
