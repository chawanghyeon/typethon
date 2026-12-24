import ast

from typethon.diagnostics.errors import source_lines
from typethon.syntax.astutil import tree_text
from typethon.syntax.expressions import dotted_name
from typethon.syntax.rebinding import Position, end, start, statement_at
from typethon.syntax.walk import children

LATE = (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
STATEMENTS = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return, ast.If, ast.For, ast.Raise, ast.With)


def always_read(node: ast.AST) -> list[ast.AST]:
    if isinstance(node, ast.BoolOp):
        return list(node.values[:1])
    if isinstance(node, ast.IfExp):
        return [node.test]
    if isinstance(node, ast.With):
        return [node.items[0].context_expr]
    if isinstance(node, LATE):
        return []
    return [part for part in children(node) if isinstance(part, ast.expr | ast.keyword)]


def reads_always(node: ast.AST, place: tuple[Position, Position]) -> bool:
    if isinstance(node, ast.expr) and (start(node), end(node)) == place:
        return True
    return any(reads_always(part, place) for part in always_read(node))


def held_before(source: str, e: ast.expr) -> tuple[ast.stmt, str] | None:
    held = statement_at(source, start(e))
    if not isinstance(held, STATEMENTS) or not reads_always(held, (start(e), end(e))):
        return None
    line = source_lines(source)[held.lineno - 1]
    before = line.encode()[: held.col_offset].decode()
    chained = isinstance(held, ast.If) and line[len(before) :].startswith("elif")
    return None if before.strip() or chained else (held, before)


def asserted_before(source: str, e: ast.expr) -> tuple[ast.stmt, str] | None:
    found = held_before(source, e) if dotted_name(e) is not None else None
    return None if found is None else (found[0], f"{found[1]}assert {tree_text(e)} is not None\n")
