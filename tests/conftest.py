from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from radar.models import ChannelPost  # noqa: E402
from radar.storage.db import Storage  # noqa: E402

SAMPLES = ROOT / "tests" / "samples"


@pytest.fixture
async def storage(tmp_path):
    s = Storage(tmp_path / "t.db")
    await s.connect()
    yield s
    await s.close()


@pytest.fixture
def cfg():
    return SimpleNamespace(snooze_hours=3.0, poll_interval_sec=300, max_backlog_cards=8)


def make_post(
    pid: int = 1,
    text: str = "Нужен Telegram-бот для записи в кофейню. Бюджет 15 000 ₽. Контакт: @coffee_owner",
    channel: str = "testchan",
    hours_ago: float = 1.0,
    links: list[str] | None = None,
) -> ChannelPost:
    return ChannelPost(
        channel=channel,
        post_id=pid,
        text=text,
        posted_at=datetime.now(timezone.utc) - timedelta(hours=hours_ago),
        url=f"https://t.me/{channel}/{pid}",
        channel_title="Test",
        links=links or [],
    )
