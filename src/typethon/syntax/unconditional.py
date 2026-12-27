import ast

from typethon.diagnostics.errors import source_lines
from typethon.syntax.astutil import tree_text
from typethon.syntax.call_effects import Effects
from typethon.syntax.calls import steps_of
from typethon.syntax.expressions import dotted_name
from typethon.syntax.names import untaken
from typethon.syntax.rebinding import Position, end, function_path, path_to, start, statement_at, taken_names
from typethon.syntax.scopes import Comprehension
from typethon.syntax.statements import assigned_targets
from typethon.syntax.walk import children, walk

STATEMENTS = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return, ast.If, ast.For, ast.Raise, ast.With)


def in_order(node: ast.AST) -> list[ast.AST]:
    if isinstance(node, ast.Lambda):
        return []
    if isinstance(node, ast.Assign | ast.AnnAssign):
        return [part for part in (node.value, *assigned_targets(node)) if part is not None]
    return [part for part in children(node) if isinstance(part, ast.expr | ast.keyword)]


def always_read(node: ast.AST) -> list[ast.AST]:
    if isinstance(node, ast.BoolOp):
        return [node.values[0]]
    if isinstance(node, ast.Compare):
        return [node.left, node.comparators[0]]
    if isinstance(node, ast.IfExp):
        return [node.test]
    if isinstance(node, ast.With):
        return [node.items[0].context_expr]
    if isinstance(node, Comprehension):
        return [node.generators[0].iter]
    return in_order(node)


def reads_always(node: ast.AST, place: tuple[Position, Position]) -> bool:
    if isinstance(node, ast.expr) and (start(node), end(node)) == place:
        return True
    return any(reads_always(part, place) for part in always_read(node))


def read_first(node: ast.AST, place: tuple[Position, Position]) -> list[ast.AST]:
    first: list[ast.AST] = []
    for part in always_read(node):
        if reads_always(part, place):
            return [*first, *read_first(part, place)]
        first.append(part)
    return []


def steps_before(held: ast.stmt, e: ast.expr) -> list[ast.AST]:
    place = start(e), end(e)
    if reads_always(held, place):
        return [n for part in read_first(held, place) for n in steps_of(part)]
    return [n for n in steps_of(held) if end(n) <= start(e)]


def changed_first(tree: ast.Module, e: ast.expr) -> bool:
    path, inner = path_to(tree, start(e)), function_path(tree, start(e))
    if not path or isinstance(path[-1].stmt, ast.While):
        return bool(path)
    return Effects(tree, inner[0].parent if inner else tree).may_change(steps_before(path[-1].stmt, e), e)


def held_before(source: str, e: ast.expr) -> tuple[ast.stmt, str] | None:
    held = statement_at(source, start(e))
    if not isinstance(held, STATEMENTS) or not reads_always(held, (start(e), end(e))):
        return None
    line = source_lines(source)[held.lineno - 1]
    before = line.encode()[: held.col_offset].decode()
    chained = isinstance(held, ast.If) and line[len(before) :].startswith("elif")
    return None if before.strip() or chained else (held, before)


def is_asserted(tree: ast.Module, e: ast.expr, line: str) -> bool:
    step = path_to(tree, start(e))[-1]
    above = step.block[step.index - 1] if step.index else None
    return isinstance(above, ast.Assert) and tree_text(above) == line


def asserted_before(source: str, e: ast.expr) -> tuple[ast.stmt, str] | None:
    found = held_before(source, e) if dotted_name(e) is not None else None
    tree, line = ast.parse(source), f"assert {tree_text(e)} is not None"
    if found is None or is_asserted(tree, e, line) or changed_first(tree, e):
        return None
    return found[0], f"{found[1]}{line}\n"


def is_stored(held: ast.stmt, e: ast.expr) -> bool:
    kept = [n for n in walk(held) if isinstance(getattr(n, "ctx", None), ast.Store | ast.Del)]
    return any(isinstance(n, ast.expr) and (start(n), end(n)) == (start(e), end(e)) for n in kept)


def named_before(source: str, e: ast.expr) -> tuple[ast.stmt, str, str] | None:
    found = held_before(source, e) if isinstance(e, ast.Call | ast.Subscript | ast.Attribute) else None
    if found is None or is_stored(found[0], e) or steps_before(found[0], e):
        return None
    tree, (held, indent) = ast.parse(source), found
    path = function_path(tree, start(e))
    name = untaken("found", taken_names(tree, path[0].parent if path else tree))
    given = f"{indent}{name} = {ast.get_source_segment(source, e)}\n"
    return held, name, f"{given}{indent}assert {name} is not None\n"
