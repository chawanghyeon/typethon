import ast
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    FILE_START,
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    deleted_lines,
    error_at,
    error_in,
    help_only,
    inserted,
    replaced,
    source_lines,
    span_of,
)
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import call_args, calls_builtin
from typethon.syntax.expressions import dotted_name, named
from typethon.syntax.walk import walk
from typethon.validate.imports import end_line


def validate_guards(tree: ast.Module, required: bool, errors: Diagnostics) -> ast.stmt | None:
    other = next((s for s in tree.body if isinstance(s, ast.If) and tests_name(s) and not is_main_guard(s)), None)
    if other is not None:
        raise error_at(
            other,
            Code.INVALID_ENTRY_POINT,
            f"a module tests `__name__` only in the {GUARD}, without an `else`",
            guard_written(other) or help_only("run what an import should do as a statement of the module"),
        )
    guards = [node for node in tree.body if is_main_guard(node)]
    if not guards and not required:
        return None
    if not guards:
        fix = Fix(f"add the {GUARD} as the last statement", Applicability.SAFE, (inserted(end_line(tree), GUARD_TEXT),))
        raise error_in(
            FILE_START, Code.INVALID_ENTRY_POINT, f"the program has no {GUARD}, so CPython never runs `main`", fix=fix
        )
    if len(guards) > 1:
        raise twice(guards[0], guards[1], errors.text_at(guards[0]))
    if tree.body[-1] is not guards[0]:
        span = span_of(guards[0])
        held = "\n\n" + written_lines(errors.text_at(guards[0]), span.line, span.end_line)
        moved = (deleted_lines(guards[0]), inserted(end_line(tree), held))
        raise error_at(
            guards[0],
            Code.INVALID_ENTRY_POINT,
            f"the {GUARD} must be the last statement; CPython runs it before the definitions below it exist",
            Fix(f"move the {GUARD} to the end", Applicability.UNSAFE, moved),
        )
    return guards[0].body[0]


def written_lines(text: str, first: int, last: int) -> str:
    return "".join(f"{line}\n" for line in source_lines(text)[first - 1 : last])


def merged(first: ast.If, second: ast.If, text: str) -> Fix:
    apart = all(guard.body[0].lineno > (guard.test.end_lineno or 0) for guard in (first, second))
    if not apart or first.body[0].col_offset != second.body[0].col_offset:
        return help_only(f"write the statements of both in one {GUARD}, the last statement of the program")
    top, inside = span_of(first.test).end_line + 1, span_of(second.test).end_line + 1
    held = written_lines(text, top, span_of(first).end_line)
    edits = (deleted_lines(first), inserted(inside, held))
    return Fix(f"write the statements of both in the second {GUARD}", Applicability.UNSAFE, edits)


def twice(first: ast.If, second: ast.If, text: str) -> CompileError:
    message = f"the {GUARD} appears twice; "
    if tree_text(first) != tree_text(second):
        return error_at(second, Code.INVALID_ENTRY_POINT, f"{message}a program has one", merged(first, second, text))
    fix = Fix(f"remove the second {GUARD}", Applicability.UNSAFE, (deleted_lines(second),))
    return error_at(second, Code.INVALID_ENTRY_POINT, f"{message}CPython would run `main` twice", fix)


def guard_written(node: ast.If) -> Fix | None:
    test = node.test
    if node.orelse or not isinstance(test, ast.Compare) or not isinstance(test.ops[0], ast.Eq | ast.Is):
        return None
    sides = [test.left, *test.comparators]
    texts = [s.value.strip("_") for s in sides if isinstance(s, ast.Constant) and isinstance(s.value, str)]
    if len(sides) != 2 or texts != ["main"] or not any(named(s, ("__name__",)) for s in sides):
        return None
    return Fix(f"write the {GUARD}", Applicability.UNSAFE, (replaced(test, GUARD_TEST),))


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


GUARD = '`if __name__ == "__main__"` guard'


GUARD_TEST = '__name__ == "__main__"'
GUARD_TEXT = '\n\nif __name__ == "__main__":\n    main()\n'
