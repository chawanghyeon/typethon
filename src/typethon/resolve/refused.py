import ast
import warnings

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    error_at,
    help_only,
    inserted,
)
from typethon.syntax.astutil import tree_text
from typethon.syntax.branches import removed
from typethon.syntax.walk import walk

LATE_FUTURE = "from __future__ imports must occur at the beginning of the file"
LATE_NONLOCAL = "nonlocal declaration"


def statement_at(tree: ast.Module, line: int) -> ast.stmt:
    nodes = [n for n in walk(tree) if isinstance(n, ast.stmt) and n.lineno <= line <= (n.end_lineno or n.lineno)]
    return [tree.body[0], *nodes][-1]


def moved_up(text: str, node: ast.stmt, message: str) -> Fix | None:
    if message == LATE_FUTURE:
        edits = (inserted(0, f"{tree_text(node)}\n"), removed(text, node))
        return Fix("move it to the top of the file", Applicability.SAFE, edits)
    return help_only("move it to the top of its function") if message.endswith(LATE_NONLOCAL) else None


def refusal(text: str, e: SyntaxError) -> CompileError:
    node = statement_at(ast.parse(text), e.lineno or 1)
    return error_at(node, Code.INVALID_SYNTAX, e.msg, moved_up(text, node, e.msg))


def compile_text(text: str) -> None:
    try:
        compile(text, "<program>", "exec", dont_inherit=True)
    except SyntaxError as e:
        raise refusal(text, e) from None


def check_with_python(errors: Diagnostics) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for file, top in errors.tops.items():
            with errors.within(file=None if file < 0 else file):
                compile_text(top.text)
