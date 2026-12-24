from pathlib import Path

import pytest

from typethon.diagnostics.codes import Code

FIXED = sorted((Path(__file__).parents[1] / "ui").glob("*/*.fixed"))
CONTRACTS = [
    (Code.READONLY_PARAMETER, "inout["),
    (Code.READONLY_PARAMETER, "own["),
    (Code.MOVE_OUT_OF_BORROW, "borrow["),
    (Code.READONLY_GLOBAL, "global "),
    (Code.MISSING_ANNOTATION, " -> "),
    (Code.MISSING_ANNOTATION, ": "),
]


def writes(fixed: Path, code: Code, contract: str) -> bool:
    rejected = f"error[{code}]" in fixed.with_suffix(".err").read_text()
    return rejected and fixed.read_text().count(contract) > fixed.with_suffix(".py").read_text().count(contract)


@pytest.mark.parametrize(("code", "contract"), CONTRACTS)
def test_a_missing_contract_comes_with_the_edit_that_writes_it(code: Code, contract: str) -> None:
    assert [path.stem for path in FIXED if writes(path, code, contract)] != []
