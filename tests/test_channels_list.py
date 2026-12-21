"""Список каналов Радара: читается из channels.txt при каждом старте, без freelance.tg и дублей."""

from radar.config import BASE_DIR, Settings
from radar.main import load_channels


def test_channels_file_is_it_list_without_freelance_tg():
    channels = load_channels(Settings(_env_file=None, channels_file=BASE_DIR / "channels.txt"))
    assert channels, "список каналов пуст"
    assert len(channels) == len(set(channels)), "дубли в channels.txt"
    assert all(c == c.lower() for c in channels)
    assert not any("freelancetg" in c or c == "freelance_tg" for c in channels), "freelance.tg запрещён"
    for must in ("vakansii_tehspecialists", "vakansii_dev", "vakansii_tech"):
        assert must in channels
    # чисто не-IT каналы из старого списка отключены
    for gone in ("editors_video", "panteon_work", "flow_reels_jobs", "copywriter_vacancies", "motionhunter"):
        assert gone not in channels


def test_startup_reads_channels_from_file_not_db():
    """Каналы берутся из channels.txt репозитория, а не из таблицы channels в БД."""
    src = (BASE_DIR / "radar" / "main.py").read_text(encoding="utf-8")
    assert "channels=load_channels(cfg)" in src
