import ast

from typethon.diagnostics.errors import Edit, deleted_lines
from typethon.syntax.expressions import is_ellipsis
from typethon.syntax.rebinding import blocks
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import walk

OVERLOAD = "overload"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def marks(s: ast.stmt) -> bool:
    return isinstance(s, FUNCTIONS) and any(isinstance(d, ast.Name) and d.id == OVERLOAD for d in s.decorator_list)


def says_nothing(s: ast.stmt) -> bool:
    return isinstance(s, ast.Pass) or is_docstring(s) or (isinstance(s, ast.Expr) and is_ellipsis(s.value))


def replaced_later(block: list[ast.stmt], at: int) -> bool:
    held = block[at]
    if not isinstance(held, FUNCTIONS) or not all(map(says_nothing, held.body)):
        return False
    last = next((s for s in block[at + 1 :] if not marks(s)), None)
    return isinstance(last, FUNCTIONS) and last.name == held.name


def without_overloads(source: str) -> tuple[Edit, ...]:
    tree = ast.parse(source)
    found = [(b, i) for n in walk(tree) for b in blocks(n) for i, s in enumerate(b) if marks(s)]
    named = [n for n in walk(tree) if isinstance(n, ast.Name) and n.id == OVERLOAD]
    if len(named) != len(found) or not all(replaced_later(b, i) for b, i in found):
        return ()
    return tuple(deleted_lines(b[i]) for b, i in found)
