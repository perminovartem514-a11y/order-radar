"""Тексты экранов меню (/start, Статус, Отложенные, Каналы, Помощь). Чистые функции от данных."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from radar.services.cards import esc, fmt_msk, make_title
from radar.storage.db import parse_iso
from radar.texts import ru

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
COVER_PATH = ASSETS_DIR / "cover.jpg"

_LLM_NAMES = {
    "gigachat": "GigaChat",
    "openai": "OpenAI",
    "keywords": "Шаблон (без ИИ)",
    "none": "Шаблон (без ИИ)",
}


def format_llm_name(provider: str | None) -> str:
    raw = (provider or "none").strip()
    return _LLM_NAMES.get(raw.lower(), esc(raw))


def start_text(
    channels: int,
    interval_min: int,
    snooze_hours: float,
    new_owner: bool = False,
    *,
    bots_only: bool = False,
    llm_provider: str = "none",
) -> str:
    _ = snooze_hours
    mode = ru.START_MODE_BOTS if bots_only else ru.START_MODE_ALL
    text = ru.START_CAPTION.format(
        channels=channels,
        mode=mode,
        llm=format_llm_name(llm_provider),
        interval=interval_min,
    )
    return text + (ru.START_NEW_OWNER if new_owner else "")


def status_text(
    *,
    last_cycle: str | None,
    interval_min: int,
    mode: str,
    channel_rows: dict[str, dict[str, Any]],
    channels: list[str],
    stats: dict[str, int],
    bots_only: bool = False,
) -> str:
    ok = sum(
        1
        for c in channels
        if (channel_rows.get(c.lower()) or {}).get("last_ok_at")
        and not (channel_rows.get(c.lower()) or {}).get("last_error")
    )
    state = ru.STATE_RUNNING.format(interval=interval_min) if last_cycle else ru.STATE_STARTING
    mode_txt = (
        ru.MODE_KEYWORDS
        if mode in ("keywords", "none", "")
        else ru.MODE_LLM.format(provider=format_llm_name(mode))
    )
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
    items: list[str] = []
    for i, r in enumerate(rows, 1):
        items.append(
            ru.LATER_ITEM.format(
                i=i,
                url=esc(r["url"]),
                title=esc(make_title(r["text"])),
                until=fmt_msk(parse_iso(r.get("snooze_until"))),
            )
        )
    lines.append("<blockquote>" + "\n".join(items) + "</blockquote>")
    return "\n".join(lines)


def channels_text(channels: list[str], channel_rows: dict[str, dict[str, Any]]) -> str:
    ok_n = wait_n = err_n = 0
    items: list[str] = []
    for c in channels:
        row = channel_rows.get(c.lower()) or {}
        if row.get("last_error"):
            err_n += 1
            icon, note = "⚠️", ru.CHANNEL_NOTE_ERR
        elif row.get("last_ok_at"):
            ok_n += 1
            last = parse_iso(row.get("last_post_at"))
            icon, note = "🟢", ru.CHANNEL_NOTE_LAST.format(last=fmt_msk(last)) if last else ""
        else:
            wait_n += 1
            icon, note = "⚪️", ru.CHANNEL_NOTE_WAIT
        items.append(ru.CHANNEL_ITEM.format(icon=icon, channel=esc(c), note=note))

    header = ru.CHANNELS_HEADER.format(n=len(channels), ok=ok_n, wait=wait_n, err=err_n)
    out = [header]
    total_len = len(header)
    shown = 0
    for item in items:
        if total_len + len(item) + 1 > 3950:
            break
        out.append(item)
        total_len += len(item) + 1
        shown += 1
    if shown < len(items):
        out.append(ru.CHANNELS_MORE.format(rest=len(items) - shown))
    return "\n".join(out)


def help_text(snooze_hours: float = 2.0) -> str:
    snooze = f"{snooze_hours:g} ч"
    return ru.HELP.format(snooze=snooze)
