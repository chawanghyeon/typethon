from pathlib import Path

import pytest
from support.native import CALLABLE, build_modules_beside, expected_output, run_as_module


@pytest.mark.parametrize("path", CALLABLE, ids=lambda p: p.stem)
def test_a_program_imported_as_a_module_prints_what_it_prints_as_a_program(path: Path, tmp_path: Path) -> None:
    build_modules_beside(path, CALLABLE)
    got = run_as_module(path, tmp_path)
    assert (got.returncode, got.stderr) == (0, "")
    assert got.stdout == expected_output(path)
