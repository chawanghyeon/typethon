import os
import pathlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePath

import tinypkg


@dataclass
class Entry:
    place: Path
    size: int


def size(p: Path) -> int:
    return len(p.read_bytes())


def beside(p: Path, name: str) -> Path:
    return p.parent / name


def maybe(p: Path | None = None) -> list[Path]:
    return [p] if p is not None else []


def told(p: str | Path | int) -> str:
    if isinstance(p, Path):
        return f"path {p}"
    return f"other {p}"


def pure(p: pathlib.PurePath) -> PurePath:
    return p / "x"


def entries(given: dict[Path, int], start: Path = Path("top")) -> list[Entry]:
    return [Entry(start / p, n) for p, n in given.items()]


def mapped(f: Callable[[Path], Path], p: Path) -> tuple[Path, str]:
    return f(p), os.fspath(p)


def shown() -> None:
    print(tinypkg.told(beside), tinypkg.told(entries), tinypkg.told(mapped), sep="\n")
    print(tinypkg.apply(beside, Path("/a/b"), "z"), tinypkg.hint(pure, "p"))
