from pathlib import Path

from support.native import both, reported

from typethon.driver import extension_code

MODULE = """from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Literal


@dataclass
class Entry:
    path: Path
    size: int


def parent(path: Path) -> Path:
    return path.parent


def named(path: str | Path, deep: bool = False) -> str:
    made = Path(path)
    return str(made.parent) if deep else made.name


def stem(path: str | os.PathLike[str] | None = None) -> str | None:
    return None if path is None else Path(path).stem


def above(path: PurePath) -> PurePath:
    return path.parent


def names(paths: list[Path], texts: list[str]) -> list[str]:
    return [p.name for p in paths] + [t.upper() for t in texts]


def table(paths: dict[str, Path]) -> dict[Path, int]:
    return {p: len(name) for name, p in paths.items()}


def first(paths: list[Path | None]) -> Path | None:
    return paths[0]


def kind(value: Path | int) -> str:
    if isinstance(value, Path):
        return value.name
    return str(value + 1)


def modes(given: list[Literal["r", "w"]], other: list[str]) -> int:
    return len(given) + len(other)
"""

CALLS = """from pathlib import Path

import mod

print(repr(mod.parent(Path("a/b/c"))), mod.named("a/b"), mod.named(Path("a/b"), True), mod.stem(Path("x.txt")))
print(mod.stem("y.txt"), mod.stem(), mod.names([Path("a/b")], ["c"]), mod.table({"k": Path("q/r")}))
print(mod.first([Path("a")]), mod.first([None]), mod.kind(Path("m/n")), mod.kind(3), mod.modes(["r"], ["z"]))
e = mod.Entry(Path("a/b"), 3)
print(repr(e.path), e.size, repr(e), e == mod.Entry(Path("a//b"), 3))
"""

WRONG = [
    "mod.parent('a/b')",
    "mod.names(['a'], ['b'])",
    "mod.names([], [__import__('pathlib').Path('b')])",
    "mod.named(3)",
    "mod.modes(['q'], [])",
    "mod.above(__import__('pathlib').PureWindowsPath('C:/work'))",
]
ERRORS = [
    "TypeError parent() argument 'path' must be Path, not str",
    "TypeError names() argument 'paths' item 0 must be Path, not str",
    "TypeError names() argument 'texts' item 0 must be str, not PosixPath",
    "TypeError named() argument 'path' must be str | Path, not int",
    "ValueError modes() argument 'given' item 0 must be Literal['r', 'w'], not 'q'",
    "TypeError above() argument 'path' must be PurePosixPath, not PureWindowsPath",
]


def test_a_path_crosses_as_the_path_of_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, CALLS)
    assert got == want


def test_a_text_is_no_path_and_a_path_no_text(tmp_path: Path) -> None:
    got, _ = both(tmp_path, MODULE, reported(WRONG))
    assert got.splitlines() == ERRORS


def test_the_stub_names_the_path_of_python() -> None:
    stub = extension_code(MODULE, "mod")[1]
    assert "from pathlib import Path" in stub.splitlines()
    assert "def named(path: str | Path, deep: bool = ...) -> str: ..." in stub
