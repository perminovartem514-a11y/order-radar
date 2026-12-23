"""Список каналов Радара: читается из channels.txt при каждом старте, без freelance.tg и дублей."""

from radar.config import BASE_DIR, Settings
from radar.main import load_channels


def test_channels_file_valid_with_metabox_and_no_freelance_tg():
    channels = load_channels(Settings(_env_file=None, channels_file=BASE_DIR / "channels.txt"))
    assert channels, "список каналов пуст"
    assert len(channels) >= 30, f"ожидали расширенный список (30+ каналов), получили {len(channels)}"
    assert len(channels) == len(set(channels)), "дубли в channels.txt"
    assert all(c == c.lower() for c in channels)
    assert not any("freelancetg" in c or c == "freelance_tg" or "freelance.tg" in c for c in channels), "freelance.tg запрещён"
    removed = {"editors_video", "searcheditorr", "flow_reels_jobs", "vakansii_reelsmaker", "reelsmakervacancy", "panteon_work", "motionhunter", "cgfreelance", "vakansii_smm", "targetsmmvakansii", "digital_jobster", "aicreative_jobs"}
    assert not removed & set(channels), "чисто видео/SMM-каналы не нужны"
    assert "metaboxwork" in channels, "биржа труда MetaBox (metaboxwork) должна быть в списке"
    for must in (
        "vakansii_tehspecialists",
        "zakaz_design",
        "freelancetaverna",
        "rabota_v_ii",
        "sound_jobs",
        "copywriter_vacancies",
    ):
        assert must in channels


def test_startup_reads_channels_from_file_not_db():
    """Каналы берутся из channels.txt репозитория, а не из таблицы channels в БД."""
    src = (BASE_DIR / "radar" / "main.py").read_text(encoding="utf-8")
    assert "channels=load_channels(cfg)" in src
