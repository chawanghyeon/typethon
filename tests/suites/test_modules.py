from pathlib import Path

import pytest
from support.native import CALLABLE, OPTIMIZED, PROGRAM_ONLY, build_modules_beside, expected_output, run_as_module

RELEASED = [p for p in OPTIMIZED if not p.stem.startswith(PROGRAM_ONLY)]


def prints_as_a_program(path: Path, others: list[Path], optimized: bool, folder: Path) -> None:
    build_modules_beside(path, others, optimized)
    got = run_as_module(path, folder, optimized=optimized)
    assert (got.returncode, got.stderr) == (0, "")
    assert got.stdout == expected_output(path)


@pytest.mark.parametrize("path", CALLABLE, ids=lambda p: p.stem)
def test_a_program_imported_as_a_module_prints_what_it_prints_as_a_program(path: Path, tmp_path: Path) -> None:
    prints_as_a_program(path, CALLABLE, False, tmp_path)


@pytest.mark.parametrize("path", RELEASED, ids=lambda p: p.stem)
def test_an_optimized_module_prints_the_same(path: Path, tmp_path: Path) -> None:
    prints_as_a_program(path, RELEASED, True, tmp_path)
