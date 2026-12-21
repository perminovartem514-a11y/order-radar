"""/start и меню: Статус, Отложенные, Каналы, Помощь."""

from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, FSInputFile, Message

from radar.handlers.common import safe_answer
from radar.keyboards import inline
from radar.services import screens
from radar.services.bots_filter import bots_only_enabled
from radar.services.radar import RadarService
from radar.storage.db import Storage, utcnow
from radar.texts import ru

log = logging.getLogger(__name__)
router = Router(name="menu")


def _llm_provider(radar: RadarService, cfg) -> str:
    mode = getattr(getattr(radar, "classifier", None), "mode", None)
    if mode:
        return mode
    resolver = getattr(cfg, "resolve_llm_provider", None)
    return resolver() if callable(resolver) else "none"


async def _status(storage: Storage, radar: RadarService, cfg) -> str:
    return screens.status_text(
        last_cycle=await storage.get_setting("last_cycle_at"),
        interval_min=cfg.poll_interval_sec // 60,
        mode=_llm_provider(radar, cfg),
        channel_rows=await storage.channel_info(),
        channels=radar.channels,
        stats=await storage.stats_since(utcnow() - timedelta(hours=24)),
        bots_only=bots_only_enabled(await storage.get_setting("bots_only")),
    )


async def _screen(name: str, storage: Storage, radar: RadarService, cfg):
    if name == "status":
        return await _status(storage, radar, cfg), inline.back()
    if name == "later":
        rows = await storage.snoozed(10)
        return screens.later_text(rows), inline.later_list([r["id"] for r in rows]) if rows else inline.back()
    if name == "channels":
        return screens.channels_text(radar.channels, await storage.channel_info()), inline.back()
    if name == "help":
        return screens.help_text(cfg.snooze_hours), inline.back()
    hide, bots = await _flags(storage)
    return screens.start_text(
        len(radar.channels),
        cfg.poll_interval_sec // 60,
        cfg.snooze_hours,
        bots_only=bots,
        llm_provider=_llm_provider(radar, cfg),
    ), inline.menu(hide, bots)


async def _flags(storage: Storage) -> tuple[bool, bool]:
    hide = await storage.get_setting("hide_exchange") == "1"
    bots = bots_only_enabled(await storage.get_setting("bots_only"))
    return hide, bots


async def _toggle_exchange(storage: Storage) -> bool:
    hide = await storage.get_setting("hide_exchange") != "1"
    await storage.set_setting("hide_exchange", "1" if hide else "0")
    return hide


async def _toggle_bots(storage: Storage) -> bool:
    on = not bots_only_enabled(await storage.get_setting("bots_only"))
    await storage.set_setting("bots_only", "1" if on else "0")
    return on


async def _send_start(message: Message, text: str, kb, cover_path: Path | None = None) -> None:
    """Отправляет обложку с подписью-дашбордом; при ошибке или отсутствии файла — тихий текстовый fallback."""
    path = cover_path if cover_path is not None else screens.COVER_PATH
    if path.is_file():
        try:
            await message.answer_photo(photo=FSInputFile(path), caption=text, reply_markup=kb)
            return
        except Exception as e:
            log.warning("Не удалось отправить обложку %s (%s) — переключаюсь на текст", path, e)
    await message.answer(text, reply_markup=kb, disable_web_page_preview=True)


@router.message(CommandStart())
async def cmd_start(message: Message, storage: Storage, radar: RadarService, cfg, new_owner: bool = False) -> None:
    hide, bots = await _flags(storage)
    text = screens.start_text(
        len(radar.channels),
        cfg.poll_interval_sec // 60,
        cfg.snooze_hours,
        new_owner,
        bots_only=bots,
        llm_provider=_llm_provider(radar, cfg),
    )
    await _send_start(message, text, inline.menu(hide, bots))
    if new_owner:  # накопленные за ночь заказы — сразу, но не больше лимита
        await radar.deliver_pending(limit=cfg.max_backlog_cards, expire_rest=True)


@router.message(Command("status"))
async def cmd_status(message: Message, storage: Storage, radar: RadarService, cfg) -> None:
    text, kb = await _screen("status", storage, radar, cfg)
    await message.answer(text, reply_markup=kb, disable_web_page_preview=True)


@router.message(Command("exchange"))
async def cmd_exchange(message: Message, storage: Storage, radar: RadarService, cfg) -> None:
    hide = await _toggle_exchange(storage)
    _, bots = await _flags(storage)
    await message.answer(ru.CB_EXCHANGE_HIDDEN if hide else ru.CB_EXCHANGE_SHOWN, reply_markup=inline.menu(hide, bots))


@router.message(Command("bots"))
async def cmd_bots(message: Message, storage: Storage, radar: RadarService, cfg) -> None:
    on = await _toggle_bots(storage)
    hide, _ = await _flags(storage)
    await message.answer(ru.CB_BOTS_ONLY if on else ru.CB_ALL_TOPICS, reply_markup=inline.menu(hide, on))


@router.message(Command("later"))
async def cmd_later(message: Message, storage: Storage, radar: RadarService, cfg) -> None:
    text, kb = await _screen("later", storage, radar, cfg)
    await message.answer(text, reply_markup=kb, disable_web_page_preview=True)


@router.message(Command("channels"))
async def cmd_channels(message: Message, storage: Storage, radar: RadarService, cfg) -> None:
    text, kb = await _screen("channels", storage, radar, cfg)
    await message.answer(text, reply_markup=kb, disable_web_page_preview=True)


@router.message(Command("help"))
async def cmd_help(message: Message, storage: Storage, radar: RadarService, cfg) -> None:
    text, kb = await _screen("help", storage, radar, cfg)
    await message.answer(text, reply_markup=kb, disable_web_page_preview=True)


@router.callback_query(F.data.startswith("m:"))
async def cb_menu(callback: CallbackQuery, storage: Storage, radar: RadarService, cfg) -> None:
    name = (callback.data or "m:home")[2:]
    toast = None
    if name == "exchange":
        toast = ru.CB_EXCHANGE_HIDDEN if await _toggle_exchange(storage) else ru.CB_EXCHANGE_SHOWN
        name = "home"
    elif name == "bots":
        toast = ru.CB_BOTS_ONLY if await _toggle_bots(storage) else ru.CB_ALL_TOPICS
        name = "home"
    await safe_answer(callback, toast)  # сразу: «часики» уходят, дальше можно не спеша
    text, kb = await _screen(name, storage, radar, cfg)
    msg = callback.message
    is_photo = bool(getattr(msg, "photo", None))
    if is_photo:
        if name == "home":
            try:
                await msg.edit_caption(caption=text, reply_markup=kb)
            except TelegramBadRequest:
                pass
        else:
            await msg.answer(text, reply_markup=kb, disable_web_page_preview=True)
        return
    try:
        await msg.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    except TelegramBadRequest:  # «message is not modified» или старое сообщение
        pass


@router.message()
async def fallback(message: Message, storage: Storage) -> None:
    hide, bots = await _flags(storage)
    await message.answer(ru.UNKNOWN_INPUT, reply_markup=inline.menu(hide, bots))
