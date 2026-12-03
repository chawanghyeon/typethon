from pathlib import Path

import pytest

from typethon import driver
from typethon.errors import CompileError

CASES = sorted((Path(__file__).parent / "ui").glob("*.py"))


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_rejected_with_expected_error(path: Path) -> None:
    with pytest.raises(CompileError) as info:
        driver.check(path.read_text())
    assert f"{info.value.line}: {info.value.message}" == path.with_suffix(".err").read_text().strip()
