from pathlib import Path

from radar.config import BASE_DIR, Settings


def _clean(monkeypatch):
    for k in ("DATA_DIR", "DB_PATH", "BOT_TOKEN", "TELEGRAM_TOKEN"):
        monkeypatch.delenv(k, raising=False)


def test_default_db_in_local_data(monkeypatch):
    _clean(monkeypatch)
    cfg = Settings(_env_file=None)
    assert cfg.db_path == BASE_DIR / "data" / "radar.db"


def test_data_dir_env_moves_db(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("DATA_DIR", "/data/storage")
    cfg = Settings(_env_file=None)
    assert cfg.db_path == Path("/data/storage/radar.db")


def test_db_path_beats_data_dir(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("DATA_DIR", "/data/storage")
    monkeypatch.setenv("DB_PATH", "/x/y.db")
    assert Settings(_env_file=None).db_path == Path("/x/y.db")


def test_empty_env_values_use_defaults(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("DB_PATH", "")
    monkeypatch.setenv("DATA_DIR", "/data/storage")
    assert Settings(_env_file=None).db_path == Path("/data/storage/radar.db")


def test_token_aliases(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("TELEGRAM_TOKEN", "123:abc")
    assert Settings(_env_file=None).telegram_token.get_secret_value() == "123:abc"
