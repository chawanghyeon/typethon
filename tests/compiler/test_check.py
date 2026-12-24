import ast
from pathlib import Path

import pytest
from support.native import GUARD

from typethon import driver
from typethon.codegen import headers
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import FILE_START, CompileError, InternalError, error_in, written_names_only
from typethon.middle.types import Kind, Mode, Type
from typethon.typeck import expressions
from typethon.typeck.state import FnCtxt

DEPTH = 12
RUN = Path(__file__).parents[1] / "run"
VARIED = ("before_model", "library_counter", "tomllib_dates", "async_children")


def nested_list(depth: int) -> tuple[str, str]:
    annotation, literal = "int", "0"
    for _ in range(depth):
        annotation, literal = f"list[{annotation}]", f"[{literal}]"
    return annotation, literal


def nested_optional(depth: int) -> str:
    expr = "n"
    for i in range(depth):
        expr = f"(None if n > {i} else {expr})"
    return expr


ANNOTATION, LITERAL = nested_list(DEPTH)
NESTED = {
    "method chain": f'    print(" a "{".strip()" * DEPTH})',
    "index chain": f"    xs: {ANNOTATION} = {LITERAL}\n    print(xs{'[0]' * DEPTH})",
    "optional branches": f"    n = 1\n    x: int | None = {nested_optional(DEPTH)}\n    print(x)",
}


@pytest.mark.parametrize("body", NESTED.values(), ids=NESTED)
def test_each_expression_is_checked_a_bounded_number_of_times(body: str, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0
    infer = expressions.infer

    def counted(cx: FnCtxt, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        nonlocal calls
        calls += 1
        return infer(cx, e, expected, use)

    monkeypatch.setattr(expressions, "infer", counted)
    source = "def main() -> None:\n" + body + GUARD
    driver.check(source)
    assert calls <= 3 * sum(isinstance(n, ast.expr) for n in ast.walk(ast.parse(source)))


def test_a_comprehension_used_as_a_receiver_has_one_local() -> None:
    source = "def main() -> None:\n    xs = [1, 3]\n    print([x * 2 for x in xs].count(6))" + GUARD
    _, bodies = driver.lower(source)
    assert [d.source for d in bodies[0].locals if d.kind is Kind.LOCAL].count("[x * 2 for x in xs]") == 1


def test_an_error_that_names_a_variable_the_compiler_made_is_an_internal_error() -> None:
    made = error_in(FILE_START, Code.MOVED_VALUE, "`$v$1` is used after it was moved")
    with pytest.raises(InternalError, match=r"\$v\$1"), written_names_only("x = 1\n"):
        raise made
    written = error_in(FILE_START, Code.MOVED_VALUE, "`'cost $12'` is used after it was moved")
    with pytest.raises(CompileError), written_names_only("x = 'cost $12'\n"):
        raise written


@pytest.mark.parametrize("name", VARIED)
def test_a_check_reads_no_file_of_the_runtime(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(package: str) -> Path:
        raise AssertionError(package)

    monkeypatch.setattr(headers, "files", refused)
    headers.header.cache_clear()
    (path,) = RUN.glob(f"*/{name}.py")
    driver.check(path.read_text())
    with pytest.raises(AssertionError):
        driver.to_c(path.read_text())
