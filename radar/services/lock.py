"""Один экземпляр бота: эксклюзивный flock на файл. Держится, пока жив процесс."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path


class AlreadyRunning(Exception):
    pass


def acquire_single_instance(path: Path | str) -> int:
    """Возвращает открытый fd (не закрывать). Бросает AlreadyRunning, если замок занят другим процессом."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        os.close(fd)
        raise AlreadyRunning(f"уже запущен другой экземпляр ({p})") from e
    os.ftruncate(fd, 0)
    os.write(fd, str(os.getpid()).encode())
    return fd
