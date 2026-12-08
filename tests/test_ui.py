import sys
from pathlib import Path

import pytest

from typethon import driver
from typethon.errors import CompileError, render_text

CASES = sorted((Path(__file__).parent / "ui").glob("*.py"))


def version(path: Path) -> tuple[int, ...]:
    return tuple(map(int, path.name.split(".")[1:-1]))


def expected_file(path: Path) -> Path:
    older = [p for p in path.parent.glob(f"{path.stem}.*.err") if version(p) <= sys.version_info[:2]]
    return max(older, key=version, default=path.with_suffix(".err"))


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_rejected_with_expected_error(path: Path, bless: bool) -> None:
    source = path.read_text()
    with pytest.raises(CompileError) as info:
        driver.check_module(source) if path.stem.startswith("module_") else driver.check(source)
    got = render_text(info.value.diagnostics, source, path.name)
    expected = expected_file(path)
    if bless:
        expected.write_text(got)
    assert got == expected.read_text()
