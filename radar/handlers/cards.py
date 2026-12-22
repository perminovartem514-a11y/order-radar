"""Кнопки карточки: Взять / Позже / Отмена / Показать отложенный. Идемпотентны к двойным нажатиям."""

from __future__ import annotations

import logging
from datetime import timedelta

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery

from radar.handlers.common import safe_answer
from radar.keyboards import inline
from radar.services.cards import esc, fmt_msk, render_card, render_taken_message
from radar.storage.db import Storage, parse_iso, utcnow
from radar.texts import ru

log = logging.getLogger(__name__)
router = Router(name="cards")


def _row_id(data: str | None) -> int | None:
    try:
        return int((data or "").split(":", 1)[1])
    except (IndexError, ValueError):
        return None


async def _edit(callback: CallbackQuery, text: str, kb) -> None:
    try:
        await callback.message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    except TelegramBadRequest as e:
        log.info("Карточку не обновить: %s", str(e)[:120])


@router.callback_query(F.data.regexp(r"^[tlxs]:\d+$"))
async def cb_card(callback: CallbackQuery, storage: Storage, cfg) -> None:
    action = callback.data[0]
    row_id = _row_id(callback.data)
    post = await storage.get_post(row_id) if row_id else None
    if post is None:
        await safe_answer(callback, ru.CB_GONE)
        return

    if action == "t":
        if not await storage.transition(row_id, ("sent", "snoozed"), "taken"):
            await safe_answer(callback, ru.CB_ALREADY)
            return
        await safe_answer(callback, ru.CB_TAKEN)
        await _edit(callback, render_card(post, "taken"), inline.open_only(post["url"], post))
        await callback.message.answer(render_taken_message(post), disable_web_page_preview=True)
        log.info("Заказ взят: post=%s", row_id)

    elif action == "l":
        until = utcnow() + timedelta(hours=cfg.snooze_hours)
        if not await storage.transition(row_id, ("sent",), "snoozed", snooze_until=until, inc_snooze=True):
            await safe_answer(callback, ru.CB_ALREADY)
            return
        await safe_answer(callback, ru.CB_SNOOZED.format(until=fmt_msk(until, with_date=False)))
        kb = inline.card(row_id, post["url"], snoozed=True, post=post)
        await _edit(callback, render_card(post, "snoozed", until, draft=post.get("draft_text")), kb)

    elif action == "x":
        if not await storage.transition(row_id, ("sent", "snoozed"), "cancelled"):
            await safe_answer(callback, ru.CB_ALREADY)
            return
        await safe_answer(callback, ru.CB_SKIPPED)
        await _edit(callback, render_card(post, "skipped"), None)

    else:  # "s" — показать отложенную карточку из списка
        if post["status"] != "snoozed":
            await safe_answer(callback, ru.CB_ALREADY)
            return
        await safe_answer(callback)
        msg = await callback.message.answer(
            render_card(post, "snoozed", parse_iso(post.get("snooze_until")), draft=post.get("draft_text")),
            reply_markup=inline.card(row_id, post["url"], snoozed=True, post=post),
            disable_web_page_preview=True,
        )
        await storage.add_card_message(row_id, msg.chat.id, msg.message_id)


@router.callback_query(F.data.regexp(r"^d:\d+$"))
async def cb_draft(callback: CallbackQuery, storage: Storage, radar) -> None:
    """Черновик отклика: показываем только владельцу (чат с ботом). Клиенту бот ничего не шлёт."""
    from radar.services.drafts import make_draft

    row_id = _row_id(callback.data)
    post = await storage.get_post(row_id) if row_id else None
    if post is None:
        await safe_answer(callback, ru.CB_GONE)
        return
    await safe_answer(callback, "Готовлю отклик…")
    text, source = await make_draft(post, getattr(radar.classifier, "llm", None))

    await storage.save_draft(row_id, text)
    post = {**post, "draft_text": text}
    # обновляем саму карточку: показанный отклик и ссылка в «✅ Взять» — один и тот же новый текст
    status = post.get("status")
    if status in ("sent", "snoozed"):
        state = "snoozed" if status == "snoozed" else "new"
        until = parse_iso(post.get("snooze_until")) if state == "snoozed" else None
        kb = inline.card(row_id, post["url"], snoozed=state == "snoozed", post=post)
        await _edit(callback, render_card(post, state, until, draft=text), kb)
    else:
        await callback.message.answer(
            ru.DRAFT_HEADER.format(source=esc(source)) + "\n\n<code>" + esc(text) + "</code>",
            disable_web_page_preview=True,
        )
    log.info("Черновик отклика показан владельцу: post=%s, %s", row_id, source)
