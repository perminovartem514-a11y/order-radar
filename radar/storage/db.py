"""SQLite-хранилище: посты, статусы, сообщения карточек, настройки, лог вызовов LLM."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiosqlite

from radar.models import ChannelPost

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL,
    post_id INTEGER NOT NULL,
    channel_title TEXT,
    text TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL,
    links TEXT NOT NULL DEFAULT '[]',
    posted_at TEXT,                -- ISO UTC
    first_seen_at TEXT NOT NULL,   -- ISO UTC
    status TEXT NOT NULL DEFAULT 'new',
    status_changed_at TEXT,
    prefilter_reason TEXT,
    llm_provider TEXT,
    llm_json TEXT,
    is_order INTEGER,
    can_agent INTEGER,
    category TEXT,
    summary TEXT,
    budget TEXT,
    deadline TEXT,
    confidence REAL,
    snooze_until TEXT,
    snooze_count INTEGER NOT NULL DEFAULT 0,
    UNIQUE(channel, post_id)
);
CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);
CREATE TABLE IF NOT EXISTS card_messages (
    post_row_id INTEGER NOT NULL,
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'card',
    PRIMARY KEY (chat_id, message_id)
);
CREATE TABLE IF NOT EXISTS channels (
    channel TEXT PRIMARY KEY,
    title TEXT,
    last_ok_at TEXT,
    last_error TEXT,
    last_post_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    provider TEXT NOT NULL,
    ok INTEGER NOT NULL
);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat() if dt else None


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class Storage:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._db: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.path)
        self._db.row_factory = aiosqlite.Row
        await self._db.execute("PRAGMA journal_mode=WAL")
        await self._db.executescript(SCHEMA)
        await self._migrate()
        await self._db.commit()

    async def _migrate(self) -> None:
        """Добавляет недостающие колонки (данные не трогаем)."""
        cur = await self.db.execute("PRAGMA table_info(posts)")
        have = {r["name"] for r in await cur.fetchall()}
        for col in ("contact_kind", "contact", "contact_url", "contact_source", "bucket", "draft_text"):
            if col not in have:
                await self.db.execute(f"ALTER TABLE posts ADD COLUMN {col} TEXT")

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    @property
    def db(self) -> aiosqlite.Connection:
        assert self._db is not None, "Storage не подключён"
        return self._db

    # ---------- посты / дедупликация ----------
    async def insert_post_if_new(self, post: ChannelPost, now: datetime | None = None) -> int | None:
        """Вставляет пост. Возвращает row id, если пост новый; None — если уже был (дедуп)."""
        now = now or utcnow()
        cur = await self.db.execute(
            """INSERT OR IGNORE INTO posts (channel, post_id, channel_title, text, url, links, posted_at, first_seen_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                post.channel,
                post.post_id,
                post.channel_title,
                post.text,
                post.url,
                json.dumps(post.links, ensure_ascii=False),
                iso(post.posted_at),
                iso(now),
            ),
        )
        await self.db.commit()
        return cur.lastrowid if cur.rowcount == 1 else None

    async def get_post(self, row_id: int) -> dict[str, Any] | None:
        cur = await self.db.execute("SELECT * FROM posts WHERE id = ?", (row_id,))
        row = await cur.fetchone()
        return dict(row) if row else None

    async def set_status(self, row_id: int, status: str, now: datetime | None = None) -> None:
        await self.db.execute(
            "UPDATE posts SET status = ?, status_changed_at = ? WHERE id = ?",
            (status, iso(now or utcnow()), row_id),
        )
        await self.db.commit()

    async def transition(
        self,
        row_id: int,
        from_statuses: tuple[str, ...],
        to_status: str,
        now: datetime | None = None,
        snooze_until: datetime | None = None,
        inc_snooze: bool = False,
    ) -> bool:
        """Атомарный переход статуса. False — если пост уже в другом статусе (двойное нажатие)."""
        placeholders = ",".join("?" * len(from_statuses))
        sql = (
            f"UPDATE posts SET status = ?, status_changed_at = ?, snooze_until = ?"
            f"{', snooze_count = snooze_count + 1' if inc_snooze else ''} "
            f"WHERE id = ? AND status IN ({placeholders})"
        )
        cur = await self.db.execute(sql, (to_status, iso(now or utcnow()), iso(snooze_until), row_id, *from_statuses))
        await self.db.commit()
        return cur.rowcount == 1

    async def save_contact(
        self, row_id: int, kind: str, contact: str | None, url: str | None, source: str | None
    ) -> None:
        await self.db.execute(
            "UPDATE posts SET contact_kind = ?, contact = ?, contact_url = ?, contact_source = ? WHERE id = ?",
            (kind, contact, url, source, row_id),
        )
        await self.db.commit()

    async def save_draft(self, row_id: int, draft_text: str | None) -> None:
        """Запоминает отклик, показанный в карточке, чтобы кнопка «✅ Взять» подставила тот же текст."""
        await self.db.execute("UPDATE posts SET draft_text = ? WHERE id = ?", (draft_text, row_id))
        await self.db.commit()

    async def posts_without_contact(self) -> list[dict[str, Any]]:
        cur = await self.db.execute("SELECT * FROM posts WHERE contact_kind IS NULL")
        return [dict(r) for r in await cur.fetchall()]

    async def channel_texts(self, channel: str) -> list[tuple[str, str]]:
        cur = await self.db.execute("SELECT text, links FROM posts WHERE channel = ?", (channel,))
        return [(r["text"], r["links"]) for r in await cur.fetchall()]

    async def save_prefilter(self, row_id: int, reason: str) -> None:
        await self.db.execute("UPDATE posts SET prefilter_reason = ? WHERE id = ?", (reason, row_id))
        await self.db.commit()

    async def save_verdict(self, row_id: int, provider: str, verdict: dict[str, Any]) -> None:
        await self.db.execute(
            """UPDATE posts SET llm_provider = ?, llm_json = ?, is_order = ?, can_agent = ?, category = ?,
               summary = ?, budget = ?, deadline = ?, confidence = ? WHERE id = ?""",
            (
                provider,
                json.dumps(verdict, ensure_ascii=False),
                int(bool(verdict.get("is_order"))),
                int(bool(verdict.get("can_agent_do_alone"))),
                verdict.get("category"),
                verdict.get("summary"),
                verdict.get("budget"),
                verdict.get("deadline"),
                verdict.get("confidence"),
                row_id,
            ),
        )
        await self.db.commit()

    async def posts_by_status(self, status: str, limit: int = 50) -> list[dict[str, Any]]:
        cur = await self.db.execute(
            "SELECT * FROM posts WHERE status = ? ORDER BY posted_at ASC, id ASC LIMIT ?", (status, limit)
        )
        return [dict(r) for r in await cur.fetchall()]

    async def due_snoozed(self, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or utcnow()
        cur = await self.db.execute(
            "SELECT * FROM posts WHERE status = 'snoozed' AND snooze_until IS NOT NULL AND snooze_until <= ?"
            " ORDER BY snooze_until ASC",
            (iso(now),),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def stats_since(self, since: datetime) -> dict[str, int]:
        s = iso(since)
        cur = await self.db.execute(
            """SELECT COUNT(*) AS seen,
                      SUM(CASE WHEN status IN ('pending','sent','taken','snoozed','cancelled')
                          THEN 1 ELSE 0 END) AS matched,
                      SUM(CASE WHEN status = 'taken' THEN 1 ELSE 0 END) AS taken,
                      SUM(CASE WHEN status = 'snoozed' THEN 1 ELSE 0 END) AS snoozed,
                      SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled
               FROM posts WHERE first_seen_at >= ?""",
            (s,),
        )
        row = await cur.fetchone()
        return {k: int(row[k] or 0) for k in row.keys()}

    # ---------- сообщения карточек ----------
    async def add_card_message(self, row_id: int, chat_id: int, message_id: int, kind: str = "card") -> None:
        await self.db.execute(
            "INSERT OR REPLACE INTO card_messages (post_row_id, chat_id, message_id, kind) VALUES (?, ?, ?, ?)",
            (row_id, chat_id, message_id, kind),
        )
        await self.db.commit()

    async def card_messages(self, row_id: int) -> list[dict[str, Any]]:
        cur = await self.db.execute(
            "SELECT * FROM card_messages WHERE post_row_id = ? AND kind = 'card' ORDER BY message_id", (row_id,)
        )
        return [dict(r) for r in await cur.fetchall()]

    # ---------- каналы ----------
    async def update_channel(
        self,
        channel: str,
        title: str | None = None,
        ok: bool = True,
        error: str | None = None,
        last_post_at: datetime | None = None,
    ) -> None:
        await self.db.execute(
            """INSERT INTO channels (channel, title, last_ok_at, last_error, last_post_at) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(channel) DO UPDATE SET
                 title = COALESCE(excluded.title, channels.title),
                 last_ok_at = COALESCE(excluded.last_ok_at, channels.last_ok_at),
                 last_error = excluded.last_error,
                 last_post_at = COALESCE(excluded.last_post_at, channels.last_post_at)""",
            (channel, title, iso(utcnow()) if ok else None, None if ok else error, iso(last_post_at)),
        )
        await self.db.commit()

    async def channel_info(self) -> dict[str, dict[str, Any]]:
        cur = await self.db.execute("SELECT * FROM channels")
        return {r["channel"]: dict(r) for r in await cur.fetchall()}

    async def channel_has_posts(self, channel: str) -> bool:
        cur = await self.db.execute("SELECT 1 FROM posts WHERE channel = ? LIMIT 1", (channel,))
        return await cur.fetchone() is not None

    # ---------- настройки (пауза) ----------
    async def get_setting(self, key: str, default: str | None = None) -> str | None:
        cur = await self.db.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = await cur.fetchone()
        return row["value"] if row else default

    async def set_setting(self, key: str, value: str) -> None:
        await self.db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await self.db.commit()

    # ---------- лимит LLM ----------
    async def log_llm_call(self, provider: str, ok: bool) -> None:
        await self.db.execute(
            "INSERT INTO llm_calls (ts, provider, ok) VALUES (?, ?, ?)", (iso(utcnow()), provider, int(ok))
        )
        await self.db.commit()

    async def llm_calls_last_hour(self) -> int:
        since = iso(utcnow() - timedelta(hours=1))
        cur = await self.db.execute("SELECT COUNT(*) AS n FROM llm_calls WHERE ts >= ?", (since,))
        row = await cur.fetchone()
        return int(row["n"])

    # ---------- владелец ----------
    async def get_owner(self) -> int | None:
        v = await self.get_setting("owner_chat_id")
        return int(v) if v and v.lstrip("-").isdigit() else None

    async def claim_owner(self, chat_id: int) -> bool:
        """Атомарно назначает владельца, если его ещё нет. True — если назначен этим вызовом."""
        cur = await self.db.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('owner_chat_id', ?)", (str(chat_id),)
        )
        await self.db.commit()
        return cur.rowcount == 1

    # ---------- выборки для бота ----------
    async def pending_newest(self, limit: int) -> list[dict[str, Any]]:
        cur = await self.db.execute(
            "SELECT * FROM posts WHERE status = 'pending' ORDER BY "
            "CASE WHEN contact_kind IN ('direct', 'other') THEN 0 ELSE 1 END, posted_at DESC, id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def expire_pending_except(self, keep_ids: list[int]) -> int:
        placeholders = ",".join("?" * len(keep_ids)) or "NULL"
        cur = await self.db.execute(
            f"UPDATE posts SET status = 'expired', status_changed_at = ? "
            f"WHERE status = 'pending' AND id NOT IN ({placeholders})",
            (iso(utcnow()), *keep_ids),
        )
        await self.db.commit()
        return cur.rowcount

    async def snoozed(self, limit: int = 20) -> list[dict[str, Any]]:
        cur = await self.db.execute(
            "SELECT * FROM posts WHERE status = 'snoozed' ORDER BY snooze_until ASC, id ASC LIMIT ?", (limit,)
        )
        return [dict(r) for r in await cur.fetchall()]

    async def count_by_status(self) -> dict[str, int]:
        cur = await self.db.execute("SELECT status, COUNT(*) AS n FROM posts GROUP BY status")
        return {r["status"]: int(r["n"]) for r in await cur.fetchall()}

    async def save_card_fields(
        self,
        row_id: int,
        *,
        category: str | None,
        summary: str | None,
        budget: str | None,
        deadline: str | None,
        reason: str | None,
        bucket: str | None = None,
    ) -> None:
        if bucket is not None:
            await self.db.execute("UPDATE posts SET bucket = ? WHERE id = ?", (bucket, row_id))
        await self.db.execute(
            "UPDATE posts SET category = COALESCE(?, category), summary = COALESCE(?, summary), "
            "budget = COALESCE(?, budget), deadline = COALESCE(?, deadline), prefilter_reason = ? WHERE id = ?",
            (category, summary, budget, deadline, reason, row_id),
        )
        await self.db.commit()
