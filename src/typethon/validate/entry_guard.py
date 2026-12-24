import ast
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    FILE_START,
    Applicability,
    Fix,
    deleted_lines,
    error_at,
    error_in,
    help_only,
    inserted,
)
from typethon.syntax.calls import call_args, calls_builtin
from typethon.syntax.expressions import dotted_name, named
from typethon.syntax.walk import walk
from typethon.validate.imports import end_line


def validate_guards(tree: ast.Module, required: bool, runner: str) -> bool:
    other = next((s for s in tree.body if isinstance(s, ast.If) and tests_name(s) and not is_main_guard(s)), None)
    if other is not None:
        raise error_at(
            other,
            Code.INVALID_ENTRY_POINT,
            f"a module tests `__name__` only in the {GUARD}, without an `else`",
            help_only("run what an import should do as a statement of the module"),
        )
    guards = [node for node in tree.body if is_main_guard(node)]
    if not guards and not required:
        return False
    if not guards:
        fix = Fix(f"add the {GUARD} as the last statement", Applicability.SAFE, (inserted(end_line(tree), GUARD_TEXT),))
        raise error_in(
            FILE_START, Code.INVALID_ENTRY_POINT, f"the program has no {GUARD}, so CPython never runs `main`", fix=fix
        )
    if len(guards) > 1:
        fix = Fix(f"remove the second {GUARD}", Applicability.UNSAFE, (deleted_lines(guards[1]),))
        raise error_at(
            guards[1], Code.INVALID_ENTRY_POINT, f"the {GUARD} appears twice; CPython would run `main` twice", fix
        )
    if tree.body[-1] is not guards[0]:
        moved = (deleted_lines(guards[0]), inserted(end_line(tree), GUARD_TEXT))
        raise error_at(
            guards[0],
            Code.INVALID_ENTRY_POINT,
            f"the {GUARD} must be the last statement; CPython runs it before the definitions below it exist",
            Fix(f"move the {GUARD} to the end", Applicability.UNSAFE, moved),
        )
    validate_guard(guards[0], runner)
    return True


def tests_name(node: ast.If) -> bool:
    return any(named(part, ("__name__",)) for part in walk(node.test))


def is_main_guard(node: ast.stmt) -> TypeGuard[ast.If]:
    if not isinstance(node, ast.If) or node.orelse:
        return False
    test = node.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def run_target(e: ast.expr, runner: str) -> ast.expr | None:
    if isinstance(e, ast.Call) and len(e.args) == 1 and not e.keywords:
        return e.args[0] if dotted_name(e.func) == runner else None
    return None


def calls_main(s: ast.stmt, runner: str) -> bool:
    if not isinstance(s, ast.Expr):
        return False
    inner = run_target(s.value, runner) or s.value
    return calls_builtin(inner, "main") and not call_args(inner)


def validate_guard(node: ast.If, runner: str) -> None:
    extra = [s for i, s in enumerate(node.body) if i or not calls_main(s, runner)]
    if extra:
        raise error_at(extra[0], Code.INVALID_ENTRY_POINT, f"the {GUARD} may only call `main()`")


GUARD = '`if __name__ == "__main__"` guard'


GUARD_TEXT = '\n\nif __name__ == "__main__":\n    main()\n'
