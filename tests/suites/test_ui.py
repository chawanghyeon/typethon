import ast
import re
from collections import Counter
from pathlib import Path

import pytest
from support import cache
from support.chosen import distinct
from support.native import build_beside, expected_file, run_cpython, runs_as_cpython

from typethon import driver
from typethon.diagnostics.errors import CompileError, Diagnostic, apply_fixes_to
from typethon.diagnostics.printed import render_text
from typethon.fixing import FIX_ROUNDS, Rounds

CASES = distinct("ui", sorted((Path(__file__).parents[1] / "ui").glob("*/*.py")))
FIXED = [path for path in CASES if path.with_suffix(".fixed").exists()]
RUNNABLE = [path for path in FIXED if not path.stem.startswith("module_") and path.parent.name != "web"]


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


def remembered(path: Path, source: str) -> list[Diagnostic] | None:
    module = path.stem.startswith("module_")
    compiler = cache.compiler() if module else cache.checker()
    return cache.computed("diagnostics", (compiler, source, module), lambda: found_in(path, source))


def rejected(path: Path, source: str) -> list[Diagnostic]:
    found = remembered(path, source)
    assert found is not None
    return found


def remaining(path: Path, source: str) -> list[Diagnostic]:
    return remembered(path, source) or []


def function_at(tree: ast.Module, line: int) -> str:
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)]
    around = [n for n in nodes if n.lineno <= line <= (n.end_lineno or line)]
    return ".".join(n.name for n in sorted(around, key=lambda n: n.lineno))


def counted(found: list[Diagnostic], source: str) -> Counter[tuple[str, str, str]]:
    tree = ast.parse(source)
    return Counter((d.code, d.message, function_at(tree, d.span.line)) for d in found)


ADDRESS = re.compile("0x[0-9a-f]+")
ENDLESS = ("class_in_function_kept", "types_of_a_request_handler", "generator_borrows", "loop_appends_to_iterated_list")
PRINTS_ANOTHER = {
    "annotated_with_its_class": "a defaultdict annotated as a dict",
    "datetime_as_date": "a datetime made a date where a date is declared",
    "exception_traceback": "a traceback made one line",
    "field_order_beside_a_statement": "an address made the fields",
    "guard_missing": "main() that nothing called",
    "guard_misspelt": "main() that nothing called",
    "guard_twice": "main() that nothing called",
    "guard_with_statements_before_definitions": "main() that nothing called",
    "held_before_use": "a whole number made a float",
    "init_print_object": "an address made the fields",
    "int_for_float": "a whole number made a float",
    "int_start_of_float": "a whole number made a float",
    "int_where_float_wanted": "a whole number made a float",
    "key_lambda_outside": "a lambda made a def",
    "numbers_handed_on_by_keyword": "a whole number made a float",
    "optional_import_installed": "a package that typethon lacks",
    "path_in_any": "a path made a text",
    "run_time_template_own_format": "an address made the fields",
    "run_time_template_values": "an address made the fields",
    "str_mixin_as_str": "a member of an enum made its value",
    "zip_outside_loop": "an iterator made a list",
}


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
    fixed, left, rounds = source, found, Rounds(unsafe=True)
    for _ in range(FIX_ROUNDS):
        old = fixed
        given = rounds.applied(left)
        (fixed,), count = apply_fixes_to([old], given, unsafe=True)
        if not count:
            break
        left = remaining(path, fixed)
        before, after = counted(given, old), counted(left, fixed)
        mended = counted([d for d in given if d.fix and d.fix.edits], old)
        assert not [key for key in mended if after[key] >= before[key]]
    assert not count
    if fixed == source:
        assert not path.with_suffix(".fixed").exists()
        return
    compare(fixed, path.with_suffix(".fixed"), bless)
    if not left and path in RUNNABLE:
        build_beside(path, RUNNABLE, suffix=".fixed")
        runs_as_cpython(fixed, tmp_path, path.stem)


@pytest.mark.parametrize("path", FIXED, ids=lambda p: p.stem)
def test_a_second_fix_changes_nothing(path: Path) -> None:
    fixed = path.with_suffix(".fixed").read_text()
    assert apply_fixes_to([fixed], remaining(path, fixed), unsafe=True) == ([fixed], 0)


@pytest.mark.parametrize(
    "path", [p for p in FIXED if p.parent.name != "web" and p.stem not in ENDLESS], ids=lambda p: p.stem
)
def test_a_fixed_program_prints_what_the_original_printed(
    path: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    monkeypatch.chdir(tmp_path)
    before = run_cpython(path.read_text())
    after = run_cpython(path.with_suffix(".fixed").read_text())
    same = ADDRESS.sub("", before.stdout) == ADDRESS.sub("", after.stdout) and before.returncode == after.returncode
    assert before.returncode != 0 or same != (path.stem in PRINTS_ANOTHER)
