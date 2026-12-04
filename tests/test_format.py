from pathlib import Path

import pytest
from fuzz import check, format_program


@pytest.mark.parametrize("seed", range(3))
def test_random_format_specs_match_cpython(seed: int, tmp_path: Path) -> None:
    assert check(format_program(seed), tmp_path) is None
