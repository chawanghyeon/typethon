import sys
from collections import Counter
from pathlib import Path

import pytest
from support import cache
from support.native import runs_as_cpython

from typethon import driver
from typethon.cli import FIX_ROUNDS
from typethon.diagnostics.errors import CompileError, Diagnostic, apply_fixes_to, render_text

CASES = sorted((Path(__file__).parents[1] / "ui").glob("*/*.py"))
FIXED = [path for path in CASES if path.with_suffix(".fixed").exists()]


def version(path: Path) -> tuple[int, ...]:
    return tuple(map(int, path.name.split(".")[1:-1]))


def expected_file(path: Path) -> Path:
    older = [p for p in path.parent.glob(f"{path.stem}.*.err") if version(p) <= sys.version_info[:2]]
    return max(older, key=version, default=path.with_suffix(".err"))


def checked(path: Path, source: str) -> None:
    if path.stem.startswith("module_"):
        driver.check_module(source)
    else:
        driver.check(source)


def found_in(path: Path, source: str) -> list[Diagnostic] | None:
    try:
        checked(path, source)
    except CompileError as e:
        return e.diagnostics
    return None


def rejected(path: Path, source: str) -> list[Diagnostic]:
    module = path.stem.startswith("module_")
    found = cache.computed("diagnostics", (cache.compiler(), source, module), lambda: found_in(path, source))
    assert found is not None
    return found


def remaining(path: Path, source: str) -> list[Diagnostic]:
    return found_in(path, source) or []


def counted(found: list[Diagnostic]) -> Counter[tuple[str, str]]:
    return Counter((d.code, d.message) for d in found)


def compare(got: str, expected: Path, bless: bool) -> None:
    if bless:
        expected.write_text(got)
    assert got == expected.read_text()


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_rejected_with_expected_error(path: Path, bless: bool) -> None:
    source = path.read_text()
    compare(render_text(rejected(path, source), source, path.name), expected_file(path), bless)


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_each_fix_gives_the_expected_source_and_removes_its_error(path: Path, bless: bool, tmp_path: Path) -> None:
    source, found = path.read_text(), rejected(path, path.read_text())
    fixed, left = source, found
    for _ in range(FIX_ROUNDS):
        (fixed,), count = apply_fixes_to([fixed], left, unsafe=True)
        if not count:
            break
        given, left = left, remaining(path, fixed)
        before, after = counted(given), counted(left)
        assert not [key for key in counted([d for d in given if d.fix and d.fix.edits]) if after[key] >= before[key]]
    assert not count
    if fixed == source:
        assert not path.with_suffix(".fixed").exists()
        return
    compare(fixed, path.with_suffix(".fixed"), bless)
    if not left and not path.stem.startswith("module_") and path.parent.name != "web":
        runs_as_cpython(fixed, tmp_path)


@pytest.mark.parametrize("path", FIXED, ids=lambda p: p.stem)
def test_a_second_fix_changes_nothing(path: Path) -> None:
    fixed = path.with_suffix(".fixed").read_text()
    assert apply_fixes_to([fixed], remaining(path, fixed), unsafe=True) == ([fixed], 0)
