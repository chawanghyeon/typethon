import ast

import pytest
from native import GUARD

from typethon import driver
from typethon.check import Checker
from typethon.types import Kind, Mode, Type

DEPTH = 12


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
    infer = Checker.infer

    def counted(self: Checker, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        nonlocal calls
        calls += 1
        return infer(self, e, expected, use)

    monkeypatch.setattr(Checker, "infer", counted)
    source = "def main() -> None:\n" + body + GUARD
    driver.check(source)
    assert calls <= 3 * sum(isinstance(n, ast.expr) for n in ast.walk(ast.parse(source)))


def test_a_comprehension_used_as_a_receiver_has_one_local() -> None:
    source = "def main() -> None:\n    xs = [1, 3]\n    print([x * 2 for x in xs].count(6))" + GUARD
    _, bodies = driver.lower(source)
    assert [d.source for d in bodies[0].locals if d.kind is Kind.LOCAL].count("[x * 2 for x in xs]") == 1
