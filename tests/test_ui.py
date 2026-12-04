from pathlib import Path

import pytest

from typethon import driver
from typethon.errors import CompileError

CASES = sorted((Path(__file__).parent / "ui").glob("*.py"))


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_rejected_with_expected_error(path: Path, bless: bool) -> None:
    with pytest.raises(CompileError) as info:
        driver.check(path.read_text())
    got = f"{info.value.line}: {info.value.message}"
    expected = path.with_suffix(".err")
    if bless:
        expected.write_text(got + "\n")
    assert got == expected.read_text().strip()
