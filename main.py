"""Точка входа для хостинга (FadeHost определяет `python main.py`). То же, что `python -m radar.main`.

Первый запуск на хостинге: если в DATA_DIR ещё нет базы, а в репозитории есть seed/radar.db,
копируем снимок, чтобы не потерять владельца, настройки и уже виденные посты.
"""

import asyncio
import os
import shutil
from pathlib import Path


def _seed_db() -> None:
    seed = Path(__file__).resolve().parent / "seed" / "radar.db"
    data_dir = os.environ.get("DATA_DIR", "").strip()
    db_path = os.environ.get("DB_PATH", "").strip()
    if not seed.is_file() or not (db_path or data_dir):
        return
    target = Path(db_path) if db_path else Path(data_dir) / "radar.db"
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(seed, target)
    print(f"seed: база скопирована в {target}", flush=True)


if __name__ == "__main__":
    _seed_db()
    from radar.main import main

    asyncio.run(main())
