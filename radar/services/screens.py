"""Тексты экранов меню (Статус, Отложенные, Каналы). Чистые функции от данных."""

from __future__ import annotations

from typing import Any

from radar.services.cards import esc, fmt_msk, make_title
from radar.storage.db import parse_iso
from radar.texts import ru


def start_text(
    channels: int,
    interval_min: int,
    snooze_hours: float,
    new_owner: bool = False,
    *,
    bots_only: bool = True,
) -> str:
    snooze = f"{snooze_hours:g} ч"
    text = ru.START.format(channels=channels, interval=interval_min, snooze=snooze)
    text += ru.START_BOTS_ONLY if bots_only else ru.START_ALL_TOPICS
    return text + (ru.START_NEW_OWNER if new_owner else "")


def status_text(
    *,
    last_cycle: str | None,
    interval_min: int,
    mode: str,
    channel_rows: dict[str, dict[str, Any]],
    channels: list[str],
    stats: dict[str, int],
    bots_only: bool = True,
) -> str:
    ok = sum(
        1
        for c in channels
        if (channel_rows.get(c.lower()) or {}).get("last_ok_at")
        and not (channel_rows.get(c.lower()) or {}).get("last_error")
    )
    state = ru.STATE_RUNNING.format(interval=interval_min) if last_cycle else ru.STATE_STARTING
    mode_txt = ru.MODE_KEYWORDS if mode == "keywords" else ru.MODE_LLM.format(provider=esc(mode))
    last = fmt_msk(parse_iso(last_cycle)) if last_cycle else ru.NEVER
    return ru.STATUS.format(
        state=state,
        mode=mode_txt,
        topics=ru.TOPICS_BOTS if bots_only else ru.TOPICS_ALL,
        ok=ok,
        total=len(channels),
        last=last,
        seen=stats.get("seen", 0),
        matched=stats.get("matched", 0),
        taken=stats.get("taken", 0),
        snoozed=stats.get("snoozed", 0),
        cancelled=stats.get("cancelled", 0),
    )


def later_text(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ru.LATER_EMPTY
    lines = [ru.LATER_HEADER.format(n=len(rows))]
    for i, r in enumerate(rows, 1):
        lines.append(
            ru.LATER_ITEM.format(
                i=i,
                url=esc(r["url"]),
                title=esc(make_title(r["text"])),
                until=fmt_msk(parse_iso(r.get("snooze_until"))),
            )
        )
    return "\n".join(lines)


def channels_text(channels: list[str], channel_rows: dict[str, dict[str, Any]]) -> str:
    lines = [ru.CHANNELS_HEADER.format(n=len(channels))]
    for c in channels:
        row = channel_rows.get(c.lower()) or {}
        if row.get("last_error"):
            icon, note = "⚠️", ru.CHANNEL_NOTE_ERR
        elif row.get("last_ok_at"):
            last = parse_iso(row.get("last_post_at"))
            icon, note = "🟢", ru.CHANNEL_NOTE_LAST.format(last=fmt_msk(last)) if last else ""
        else:
            icon, note = "⚪️", ru.CHANNEL_NOTE_WAIT
        lines.append(ru.CHANNEL_ITEM.format(icon=icon, channel=esc(c), note=note))
    return "\n".join(lines)
