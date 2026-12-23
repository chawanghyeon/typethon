from pathlib import Path

import pytest
from support.native import PROGRAMS, expected_output, run_as_module

PROGRAM_ONLY = (
    "argparse_",
    "branch_borrow_or_own",
    "module_table_filled_later",
    "params_from_calls",
    "random_of_objects",
    "borrowed_into_constructor",
    "changed_globals",
    "class_attributes_assigned",
    "constructor_reads_values",
    "decorators_arguments",
    "function_value_runs_itself",
    "lending_",
    "global_rebound",
    "index_checks_alias",
    "library_functools_operator",
    "library_lru_cache",
    "lookup_key_calls",
    "program_without_main",
    "return_inferred",
    "returned_view",
    "sqlite_",
    "sqlmodel_",
)
CALLABLE = [p for p in PROGRAMS if "asyncio.run(" not in p.read_text() and not p.stem.startswith(PROGRAM_ONLY)]


@pytest.mark.parametrize("path", CALLABLE, ids=lambda p: p.stem)
def test_a_program_imported_as_a_module_prints_what_it_prints_as_a_program(path: Path, tmp_path: Path) -> None:
    got = run_as_module(path, tmp_path)
    assert (got.returncode, got.stderr) == (0, "")
    assert got.stdout == expected_output(path)
