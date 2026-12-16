"""Цикл радара: загрузить каналы → дедуп → фильтр → доставить карточки владельцу."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from radar.services.bots_filter import bots_only_enabled, is_telegram_bot_order
from radar.services.classifier import OrderClassifier
from radar.services.contacts import boilerplate_names, detect_contact, is_paywalled
from radar.services.fetcher import ChannelFetcher, FetchError
from radar.services.owner import OwnerService
from radar.storage.db import Storage, iso, parse_iso, utcnow

log = logging.getLogger(__name__)

# deliver(post_row, state, until) -> message_id ; state: "new" | "remind"
Deliver = Callable[[int, dict[str, Any], str], Awaitable[int]]


@dataclass
class CycleStats:
    channels_ok: int = 0
    channels_failed: list[str] = field(default_factory=list)
    posts_seen: int = 0
    posts_new: int = 0
    expired: int = 0
    filtered: int = 0
    rejected: int = 0
    matched: int = 0
    delivered: int = 0


class RadarService:
    def __init__(
        self,
        *,
        storage: Storage,
        fetcher: ChannelFetcher,
        classifier: OrderClassifier,
        owner: OwnerService,
        channels: list[str],
        deliver: Deliver | None = None,
        max_post_age_hours: float = 48,
        initial_backfill_hours: float = 6,
        max_cards_per_cycle: int = 10,
        channel_delay_sec: float = 3.0,
        channel_timeout_sec: float = 90.0,
    ):
        self.storage = storage
        self.fetcher = fetcher
        self.classifier = classifier
        self.owner = owner
        self.channels = channels
        self.deliver = deliver
        self.max_age = timedelta(hours=max_post_age_hours)
        self.backfill = timedelta(hours=initial_backfill_hours)
        self.max_cards = max_cards_per_cycle
        self.channel_delay = channel_delay_sec
        self.channel_timeout = channel_timeout_sec
        self._lock = asyncio.Lock()

    async def run_cycle(self, now: datetime | None = None) -> CycleStats:
        async with self._lock:
            log.info("Цикл начат, каналов %d", len(self.channels))
            stats = CycleStats()
            bots_only = bots_only_enabled(await self.storage.get_setting("bots_only"))
            for i, ch in enumerate(self.channels):
                if i and self.channel_delay:
                    await asyncio.sleep(self.channel_delay)
                await self._process_channel(ch, stats, now, bots_only=bots_only)
            await self.storage.set_setting("last_cycle_at", iso(utcnow()))
            stats.delivered = await self.deliver_pending()
            log.info(
                "Цикл: каналов ок %d, ошибок %d, постов %d, новых %d, подошло %d, отправлено %d",
                stats.channels_ok,
                len(stats.channels_failed),
                stats.posts_seen,
                stats.posts_new,
                stats.matched,
                stats.delivered,
            )
            return stats

    async def _process_channel(
        self, ch: str, stats: CycleStats, now: datetime | None, *, bots_only: bool = True
    ) -> None:
        try:
            async with asyncio.timeout(self.channel_timeout):
                await self._process_channel_inner(ch, stats, now, bots_only=bots_only)
        except TimeoutError:
            stats.channels_failed.append(ch)
            await self.storage.update_channel(ch, ok=False, error="таймаут канала")
            log.warning("Канал не ответил вовремя: %s", ch)
        except FetchError as e:
            stats.channels_failed.append(ch)
            await self.storage.update_channel(ch, ok=False, error=str(e)[:200])
            log.warning("Канал недоступен: %s", str(e)[:200])
        except Exception:
            stats.channels_failed.append(ch)
            log.exception("Ошибка обработки канала %s", ch)

    async def _process_channel_inner(
        self, ch: str, stats: CycleStats, now: datetime | None, *, bots_only: bool = True
    ) -> None:
        posts, title = await self.fetcher.fetch(ch)
        stats.channels_ok += 1
        stats.posts_seen += len(posts)
        first_time = not await self.storage.channel_has_posts(ch)
        cur_now = now or utcnow()
        boiler = boilerplate_names((p.text, p.links) for p in posts)
        for post in posts:
            row_id = await self.storage.insert_post_if_new(post, cur_now)
            if row_id is None:
                continue
            stats.posts_new += 1
            c = detect_contact(post.text, post.links, ch, boilerplate=boiler, channels=self.channels)
            await self.storage.save_contact(row_id, c.kind, c.contact, c.url, c.source)
            age = cur_now - post.posted_at if post.posted_at else None
            limit = self.backfill if first_time else self.max_age
            if age is None or age > limit:
                await self.storage.set_status(row_id, "expired")
                stats.expired += 1
                continue
            if bots_only:  # старый режим «только Telegram-боты» (флаг bots_only=1)
                d = await self.classifier.decide(post.text, ch, bots_only=True)
            else:
                d = await self.classifier.decide_bucket(post.text, ch)
                log.info("Корзина %s [%s/%s] %s: %s", d.bucket, ch, post.post_id, d.category or "-", d.reason[:120])
            if d.llm_verdict:
                await self.storage.save_verdict(row_id, d.stage, d.llm_verdict)
            await self.storage.save_card_fields(
                row_id, category=d.category, summary=d.summary, budget=d.budget, deadline=d.deadline, reason=d.reason,
                bucket=d.bucket,
            )
            if d.send and is_paywalled(c.kind, c.source):
                await self.storage.set_status(row_id, "filtered")
                await self.storage.save_card_fields(
                    row_id, category=None, summary=None, budget=None, deadline=None,
                    reason=f"платная биржа/релей ({c.source}): не показываем",
                )  # fmt: skip
                stats.filtered += 1
            elif d.send:
                await self.storage.set_status(row_id, "pending")
                stats.matched += 1
            else:
                await self.storage.set_status(row_id, "filtered" if d.stage == "prefilter" else "rejected")
                if d.stage == "prefilter":
                    stats.filtered += 1
                else:
                    stats.rejected += 1
        last = max((p.posted_at for p in posts if p.posted_at), default=None)
        await self.storage.update_channel(ch, title=title, ok=True, last_post_at=last)

    async def backfill_contacts(self) -> int:
        """Один раз разметить контакты у постов, сохранённых до появления детектора."""
        rows = await self.storage.posts_without_contact()
        boiler: dict[str, frozenset[str]] = {}
        for row in rows:
            ch = row["channel"]
            if ch not in boiler:
                boiler[ch] = boilerplate_names(await self.storage.channel_texts(ch))
            c = detect_contact(row["text"], row["links"], ch, boilerplate=boiler[ch], channels=self.channels)
            await self.storage.save_contact(row["id"], c.kind, c.contact, c.url, c.source)
        return len(rows)

    async def deliver_pending(self, limit: int | None = None, expire_rest: bool = False) -> int:
        owner = await self.owner.get()
        if owner is None or self.deliver is None:
            return 0
        limit = limit or self.max_cards
        rows = await self.storage.pending_newest(limit)
        if expire_rest:
            await self.storage.expire_pending_except([r["id"] for r in rows])
        sent = 0
        cutoff = utcnow() - self.max_age
        hide_exchange = await self.storage.get_setting("hide_exchange") == "1"
        bots_only = bots_only_enabled(await self.storage.get_setting("bots_only"))
        for row in reversed(rows):  # от старых к новым, свежий — внизу чата
            posted = parse_iso(row.get("posted_at"))
            if posted and posted < cutoff:
                await self.storage.set_status(row["id"], "expired")
                continue
            if is_paywalled(row.get("contact_kind"), row.get("contact_source")):
                await self.storage.set_status(row["id"], "filtered")  # платная биржа / freelance.tg
                continue
            if hide_exchange and row.get("contact_kind") not in ("direct", "other"):
                await self.storage.set_status(row["id"], "filtered")  # режим «только с прямым контактом»
                continue
            if bots_only and not is_telegram_bot_order(row.get("text") or "")[0]:
                await self.storage.set_status(row["id"], "filtered")  # режим «только Telegram-боты»
                continue
            if not await self.storage.transition(row["id"], ("pending",), "sent"):
                continue
            try:
                msg_id = await self.deliver(owner, row, "new")
            except Exception as e:  # сеть/лимиты/таймаут Telegram — вернём в очередь
                log.warning("Не удалось отправить карточку %s: %s", row["id"], str(e)[:200])
                await self.storage.transition(row["id"], ("sent",), "pending")
                break
            except BaseException:
                # отмена по таймауту цикла — не оставляем карточку в sent без сообщения
                await self.storage.transition(row["id"], ("sent",), "pending")
                raise
            await self.storage.add_card_message(row["id"], owner, msg_id)
            sent += 1
        return sent

    async def remind_due(self) -> int:
        owner = await self.owner.get()
        if owner is None or self.deliver is None:
            return 0
        n = 0
        bots_only = bots_only_enabled(await self.storage.get_setting("bots_only"))
        for row in await self.storage.due_snoozed():
            if bots_only and not is_telegram_bot_order(row.get("text") or "")[0]:
                await self.storage.set_status(row["id"], "filtered")
                continue
            if not await self.storage.transition(row["id"], ("snoozed",), "sent"):
                continue
            try:
                msg_id = await self.deliver(owner, row, "remind")
            except Exception as e:
                log.warning("Не удалось напомнить о %s: %s", row["id"], str(e)[:200])
                await self.storage.transition(row["id"], ("sent",), "snoozed", snooze_until=utcnow())
                break
            except BaseException:
                await self.storage.transition(row["id"], ("sent",), "snoozed", snooze_until=utcnow())
                raise
            await self.storage.add_card_message(row["id"], owner, msg_id)
            n += 1
        return n


@dataclass
class CycleWatchdog:
    """Счётчик времени с последнего успешно завершённого цикла (monotonic)."""

    timeout_sec: float
    last_completed: float = field(default_factory=time.monotonic)

    def mark(self) -> None:
        self.last_completed = time.monotonic()

    def stalled(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        return (now - self.last_completed) > self.timeout_sec


async def poll_loop(
    radar: RadarService,
    interval: int,
    *,
    cycle_timeout: float,
    watchdog: CycleWatchdog | None = None,
) -> None:
    """Опрос каналов: любой сбой/таймаут цикла логируется, цикл продолжается."""
    while True:
        try:
            async with asyncio.timeout(cycle_timeout):
                await radar.run_cycle()
            if watchdog is not None:
                watchdog.mark()
        except TimeoutError:
            log.error("Цикл радара не уложился в %.0f с — прерываю и продолжаю", cycle_timeout)
            reset = getattr(radar.fetcher, "reset", None)
            if reset is not None:
                try:
                    await reset()
                except Exception:
                    log.exception("Не удалось сбросить HTTP-клиент после таймаута цикла")
        except Exception:
            log.exception("Ошибка цикла радара")
        await asyncio.sleep(interval)


async def remind_loop(radar: RadarService, interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await radar.remind_due()
        except Exception:
            log.exception("Ошибка напоминаний")


async def watchdog_loop(
    watchdog: CycleWatchdog,
    *,
    check_every: float = 60,
    exit_func: Callable[[int], Any] = os._exit,
) -> None:
    """Если цикл не завершался дольше timeout — логируем ERROR и выходим (перезапуск снаружи)."""
    while True:
        await asyncio.sleep(check_every)
        if watchdog.stalled():
            log.error(
                "Сторожок: цикл радара не завершался более %.0f с — выхожу, чтобы перезапуститься",
                watchdog.timeout_sec,
            )
            exit_func(1)
