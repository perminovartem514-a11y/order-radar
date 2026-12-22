"""Точка входа: long polling + фоновый опрос каналов и напоминания."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, ErrorEvent

from radar.config import Settings
from radar.handlers import cards as cards_handlers
from radar.handlers import menu as menu_handlers
from radar.handlers.access import OwnerOnlyMiddleware
from radar.handlers.common import safe_answer
from radar.keyboards import inline
from radar.llm.factory import build_classifier
from radar.logging_setup import setup_logging
from radar.services.cards import is_direct, render_card
from radar.services.classifier import OrderClassifier
from radar.services.drafts import make_draft
from radar.services.fetcher import ChannelFetcher
from radar.services.lock import AlreadyRunning, acquire_single_instance
from radar.services.owner import OwnerService
from radar.services.parser import normalize_channel
from radar.services.radar import RadarService, poll_loop, remind_loop
from radar.services.watchdog import ThreadWatchdog
from radar.storage.db import Storage

log = logging.getLogger("radar")

BOT_COMMANDS = [
    BotCommand(command="start", description="Главный экран и меню"),
    BotCommand(command="status", description="Статус радара и статистика за 24ч"),
    BotCommand(command="channels", description="Список отслеживаемых каналов"),
    BotCommand(command="later", description="Отложенные заказы"),
    BotCommand(command="bots", description="Режим: все заказы / только боты"),
    BotCommand(command="exchange", description="Скрыть или показать биржи"),
    BotCommand(command="help", description="Как пользоваться радаром"),
]


def load_channels(cfg: Settings) -> list[str]:
    out: list[str] = []
    for line in cfg.channels_file.read_text(encoding="utf-8").splitlines():
        ch = normalize_channel(line)
        if ch and ch not in out:
            out.append(ch)
    return out


async def main() -> None:
    cfg = Settings()
    setup_logging(cfg.log_level)
    if not cfg.telegram_token:
        raise SystemExit("BOT_TOKEN не задан")
    try:
        lock_fd = acquire_single_instance(cfg.db_path.parent / "radar.lock")  # noqa: F841 — держим до выхода
    except AlreadyRunning as e:
        log.error("%s — выхожу", e)
        raise SystemExit(3) from e
    storage = Storage(cfg.db_path)
    await storage.connect()
    bot = Bot(
        cfg.telegram_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True),
    )
    owner = OwnerService(storage, cfg.owner_chat_id)

    async def deliver(chat_id: int, row: dict, state: str) -> int:
        draft_text, draft_source = await make_draft(row, getattr(radar.classifier, "llm", None))
        # сохраняем показанный отклик: кнопка «✅ Взять» подставит в чат именно его
        await storage.save_draft(row["id"], draft_text)
        row = {**row, "draft_text": draft_text}
        async with asyncio.timeout(cfg.telegram_send_timeout_sec):
            # со звуком — прямой контакт и напоминания; биржевые (с задержкой) — тихо
            silent = state != "remind" and not is_direct(row)
            msg = await bot.send_message(
                chat_id,
                render_card(row, state, draft=draft_text, draft_source=draft_source),
                reply_markup=inline.card(row["id"], row["url"], post=row),
                disable_notification=silent,
            )
        return msg.message_id

    llm = build_classifier(cfg, storage)
    radar = RadarService(
        storage=storage,
        fetcher=ChannelFetcher(cfg.http_timeout_sec, cfg.http_retries),
        classifier=OrderClassifier(llm, cfg.llm_min_confidence),
        owner=owner,
        channels=load_channels(cfg),
        deliver=deliver,
        max_post_age_hours=cfg.max_post_age_hours,
        initial_backfill_hours=cfg.initial_backfill_hours,
        max_cards_per_cycle=cfg.max_cards_per_cycle,
        channel_delay_sec=cfg.channel_delay_sec,
        channel_timeout_sec=cfg.channel_timeout_sec,
    )

    dp = Dispatcher()
    dp["storage"], dp["radar"], dp["cfg"] = storage, radar, cfg
    mw = OwnerOnlyMiddleware(owner)
    dp.message.outer_middleware(mw)
    dp.callback_query.outer_middleware(mw)
    dp.include_router(cards_handlers.router)
    dp.include_router(menu_handlers.router)

    @dp.errors()
    async def on_error(event: ErrorEvent) -> bool:
        if "query is too old" in str(event.exception):
            log.warning("Кнопка устарела (Telegram): %s", str(event.exception)[:100])
            return True
        log.error("Ошибка обработки апдейта: %s", event.exception, exc_info=event.exception)
        cq = event.update.callback_query
        if cq:
            await safe_answer(cq, "Что-то пошло не так, попробуй ещё раз")
        return True

    me = await bot.get_me()
    log.info(
        "Бот @%s запущен; каналов %d; фильтр %s; владелец %s",
        me.username,
        len(radar.channels),
        radar.classifier.mode,
        "задан" if await owner.get() else "ждёт первого /start",
    )
    try:
        await bot.set_my_commands(BOT_COMMANDS)
    except Exception as e:
        log.warning("Не удалось обновить список команд бота: %s", e)

    n_back = await radar.backfill_contacts()
    if n_back:
        log.info("Контакты размечены у %d старых постов", n_back)
    watchdog = ThreadWatchdog(timeout_sec=cfg.watchdog_sec)
    watchdog.start()
    tasks = [
        asyncio.create_task(
            poll_loop(radar, cfg.poll_interval_sec, cycle_timeout=cfg.cycle_timeout_sec, watchdog=watchdog)
        ),
        asyncio.create_task(remind_loop(radar, cfg.snooze_check_sec)),
    ]
    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        watchdog.stop()
        for t in tasks:
            t.cancel()
        await radar.fetcher.aclose()
        if llm:
            await llm.aclose()
        await storage.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
