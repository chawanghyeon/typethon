import contextlib
import fcntl
import functools
import hashlib
import importlib.metadata
import os
import pickle
import platform
import re
import shutil
import subprocess
import sys
import time
import zlib
from collections.abc import Callable, Generator, Iterable
from pathlib import Path
from typing import TypeVar

from typethon import manifest

T = TypeVar("T")
ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "src" / "typethon"
RUNTIME = SOURCE / "runtime"
USUAL = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "typethon" / "tests"
FOLDER = Path(os.environ.get("TYPETHON_TEST_CACHE") or USUAL)
KEPT_SECONDS = 3 * 24 * 3600
KEPT_BYTES = 4 << 30
PRUNE_SECONDS = 1800
BLOCK_BYTES = 512
DATA = ROOT / "tests" / "web" / "data"
HERE = re.compile(r"cwd|abspath|realpath|absolute|resolve|relpath|samefile")
CASES = ("run", "ui", "web")
MADE = frozenset({".venv", ".ruff_cache", ".pytest_cache", ".import_linter_cache", "__pycache__", "build", "dist"})
LISTING = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
PENDING: dict[Path, bytes] = {}


def digest(*parts: object) -> str:
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def digest_files(paths: Iterable[Path], root: Path) -> str:
    made = hashlib.sha256()
    for path in sorted(p for p in paths if p.is_file() and "__pycache__" not in p.parts):
        made.update(f"{path.relative_to(root)}\0{path.stat().st_size}\0".encode() + path.read_bytes())
    return made.hexdigest()


@functools.cache
def packages() -> str:
    return digest(sorted(f"{d.name} {d.version}" for d in importlib.metadata.distributions()))


@functools.cache
def compiler() -> str:
    return digest(sys.version, packages(), digest_files(SOURCE.rglob("*"), SOURCE))


@functools.cache
def checker() -> str:
    read = (p for p in SOURCE.rglob("*") if RUNTIME not in p.parents)
    return digest(sys.version, packages(), digest_files(read, SOURCE))


@functools.cache
def host() -> str:
    return digest(sys.version, platform.platform(), packages())


@functools.cache
def c_compiler(command: str) -> str:
    found = shutil.which(command)
    return digest(subprocess.run([found or command, "--version"], check=False, capture_output=True, text=True).stdout)


def toolchain() -> str:
    command = manifest.c_compiler()
    return digest(command, os.environ.get("CFLAGS"), c_compiler(command[0]), platform.platform())


def place(kind: str, key: str) -> Path:
    return FOLDER / kind / key[:2] / key[2:]


def load(path: Path) -> bytes | None:
    try:
        data = path.read_bytes()
        os.utime(path)
    except OSError:
        return None
    return data


@functools.cache
def data() -> str:
    dated = [(str(p.relative_to(ROOT)), p.stat().st_mtime_ns) for p in sorted(DATA.rglob("*")) if p.is_file()]
    return digest(dated, digest_files(DATA.rglob("*"), ROOT))


def surroundings(source: str) -> str:
    folder = os.getcwd() if HERE.search(source) else ""
    return digest(folder, data() if str(DATA.relative_to(ROOT)) in source else "")


@contextlib.contextmanager
def replacing(path: Path) -> Generator[Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{os.getpid()}")
    yield part
    if part.exists():
        part.replace(path)


def store(path: Path, data: bytes) -> None:
    with replacing(path) as part:
        part.write_bytes(data)


@contextlib.contextmanager
def alone(path: Path, wait: bool = True) -> Generator[bool]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_name(f"{path.name}.lock").open("w") as held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        yield True


def packed(value: object) -> bytes:
    return zlib.compress(pickle.dumps(value), 1)


def computed(kind: str, parts: tuple[object, ...], make: Callable[[], T]) -> T:
    path = place(kind, digest(*parts))
    data = load(path)
    if data is None:
        with alone(path):
            data = load(path)
            if data is None:
                data = packed(make())
                store(path, data)
    return pickle.loads(zlib.decompress(data))


def observed(kind: str, parts: tuple[object, ...], run: Callable[[], T]) -> T:
    path = place(kind, digest(*parts))
    data = PENDING.get(path) or load(path)
    if data is not None:
        return pickle.loads(zlib.decompress(data))
    value = run()
    PENDING[path] = packed(value)
    return value


def linked(kind: str, parts: tuple[object, ...], out: Path, build: Callable[[], object]) -> None:
    path = place(kind, digest(*parts))
    with alone(path):
        if load(path) is None:
            build()
            store(path, out.read_bytes())
        else:
            shutil.copyfile(path, out)
    out.chmod(0o755)


@functools.cache
def outside() -> str:
    cases = [ROOT / "tests" / name for name in CASES]
    listed = subprocess.run(LISTING, cwd=ROOT, check=False, capture_output=True, text=True).stdout.split("\0")
    files = [ROOT / name for name in listed if name] or [
        p for p in ROOT.rglob("*") if MADE.isdisjoint(p.relative_to(ROOT).parts)
    ]
    return digest(host(), toolchain(), digest_files((p for p in files if not is_case(p, cases)), ROOT))


def is_case(path: Path, cases: list[Path]) -> bool:
    return any(path.is_relative_to(case) for case in cases) and not path.is_relative_to(DATA)


@functools.cache
def every_case() -> str:
    return digest_files((p for name in CASES for p in (ROOT / "tests" / name).rglob("*")), ROOT)


def inputs(given: Iterable[object]) -> str:
    paths = [p for p in given if isinstance(p, Path)]
    cases = [ROOT / "tests" / name for name in CASES]
    if not paths or not all(is_case(p, cases) for p in paths):
        return every_case()
    whole = [p for p in paths if p.name == "main.py"]
    found = [f for p in paths for f in (project_of(p).rglob("*") if p in whole else p.parent.glob(f"{p.stem}.*"))]
    return digest_files(found, ROOT)


def project_of(path: Path) -> Path:
    return path.parents[1] if path.parent.name == "app" else path.parent


def passed_before(name: str, given: Iterable[object]) -> Path:
    return place("passed", digest(name, outside(), inputs(given)))


def settle(passed: bool) -> None:
    if passed:
        for path, data in PENDING.items():
            store(path, data)
    PENDING.clear()


def claim() -> None:
    stamp = FOLDER / "pruned"
    if stamp.exists():
        return
    FOLDER.mkdir(parents=True, exist_ok=True)
    if any(FOLDER.iterdir()):
        raise ValueError(f"TYPETHON_TEST_CACHE names {FOLDER}, which holds files the tests did not make")
    stamp.touch()


def prune() -> None:
    stamp = FOLDER / "pruned"
    if time.time() - stamp.stat().st_mtime < PRUNE_SECONDS:
        return
    stamp.touch()
    oldest, held = time.time() - KEPT_SECONDS, 0
    found = [(p.stat(), p) for p in FOLDER.rglob("*") if p.is_file()]
    for info, path in sorted(found, key=lambda item: -item[0].st_mtime):
        held += info.st_blocks * BLOCK_BYTES
        if held > KEPT_BYTES or info.st_mtime < oldest:
            path.unlink(missing_ok=True)
