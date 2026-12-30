import hashlib
import os
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Collection, Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from pathlib import Path

from typethon.manifest import cache_folder

WORKERS = 4
MOST_BYTES = 48 << 20
IN_USE = 600.0

Compile = Callable[..., None]


@contextmanager
def store() -> Generator[Path]:
    folder = cache_folder("objects")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        kept = os.access(folder, os.W_OK)
    except OSError:
        kept = False
    if kept:
        yield folder
        trim(folder)
        return
    with tempfile.TemporaryDirectory() as made:
        yield Path(made)


def trim(folder: Path) -> None:
    with suppress(OSError):
        found = [(entry.stat(), entry.path) for entry in os.scandir(folder)]
        size = sum(stat.st_size for stat, _ in found)
        for stat, path in sorted(found, key=lambda item: item[0].st_mtime):
            if size <= MOST_BYTES or stat.st_mtime > time.time() - IN_USE:
                return
            Path(path).unlink(missing_ok=True)
            size -= stat.st_size


def compiler_identity(command: list[str]) -> tuple[object, ...]:
    found = shutil.which(command[0])
    stat = os.stat(found) if found else None
    return (command, sys.version, found, stat and (stat.st_size, stat.st_mtime_ns))


def object_of(text: str, command: list[str], key: str, folder: Path, compiled: Compile) -> Path:
    kept = folder / f"{hashlib.sha256((key + text).encode()).hexdigest()}.o"
    if kept.exists():
        with suppress(OSError):
            os.utime(kept)
            return kept
    handle, made = tempfile.mkstemp(suffix=".tmp", dir=folder)
    os.close(handle)
    try:
        compiled([*command, "-x", "c", "-", "-o", made], text=text)
        os.replace(made, kept)
    finally:
        Path(made).unlink(missing_ok=True)
    return kept


def objects_of(units: Collection[str], command: list[str], folder: Path, compiled: Compile) -> list[Path]:
    key = repr(compiler_identity(command))
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda text: object_of(text, command, key, folder, compiled), units))
