import re
from pathlib import Path

import pytest

from typethon.codes import Code

ROOT = Path(__file__).parent.parent
SOURCE = "\n".join(p.read_text() for p in (ROOT / "src" / "typethon").glob("*.py") if p.name != "codes.py")
HEADER = re.compile(r"^error\[([a-z-]+)\]", re.MULTILINE)
SHOWN = {m for p in (ROOT / "tests" / "ui").glob("*.err") for m in HEADER.findall(p.read_text())}


@pytest.mark.parametrize("code", list(Code), ids=str)
def test_every_code_is_raised_somewhere(code: Code) -> None:
    assert f"Code.{code.name}" in SOURCE


@pytest.mark.parametrize("code", list(Code), ids=str)
def test_every_code_has_a_ui_case(code: Code) -> None:
    assert str(code) in SHOWN


def test_every_ui_case_names_a_known_code() -> None:
    assert SHOWN <= set(map(str, Code))
