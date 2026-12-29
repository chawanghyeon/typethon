import ast

from typethon.diagnostics.errors import source_lines
from typethon.diagnostics.private_names import written_tree
from typethon.syntax.astutil import tree_text
from typethon.syntax.call_effects import Effects
from typethon.syntax.calls import steps_of
from typethon.syntax.expressions import dotted_name
from typethon.syntax.names import untaken
from typethon.syntax.rebinding import (
    Position,
    Step,
    blocks,
    end,
    function_path,
    held_elsewhere,
    mentions,
    path_to,
    start,
    statement_at,
    taken_names,
    whole_text,
)
from typethon.syntax.scopes import Comprehension, binder_name
from typethon.syntax.statements import assigned_name, assigned_targets
from typethon.syntax.walk import children, walk

STATEMENTS = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return, ast.If, ast.For, ast.Raise, ast.With)
RAISED_BY_NONE = ("AttributeError", "TypeError", "AssertionError")
Placed = tuple[ast.stmt, str]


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


def runs_first(source: str, e: ast.expr) -> bool:
    node: ast.AST | None = statement_at(source, start(e))
    place = (start(e), end(e))
    while node is not None and not (isinstance(node, ast.expr) and (start(node), end(node)) == place):
        node = next((part for part in always_read(node) if not isinstance(part, ast.Constant)), None)
    return node is not None


def indent_of(source: str, held: ast.stmt) -> str:
    return source_lines(source)[held.lineno - 1].encode()[: held.col_offset].decode()


def held_before(source: str, e: ast.expr) -> Placed | None:
    held = statement_at(source, start(e))
    if not isinstance(held, STATEMENTS) or not reads_always(held, (start(e), end(e))):
        return None
    line, before = source_lines(source)[held.lineno - 1], indent_of(source, held)
    chained = isinstance(held, ast.If) and line[len(before) :].startswith("elif")
    return None if before.strip() or chained else (held, before)


def is_asserted(tree: ast.Module, e: ast.expr, line: str) -> bool:
    step = path_to(tree, start(e))[-1]
    above = step.block[step.index - 1] if step.index else None
    return isinstance(above, ast.Assert) and tree_text(above) == line


def catching(step: Step) -> list[ast.expr]:
    held = step.parent
    if isinstance(held, ast.With | ast.AsyncWith):
        return [item.context_expr for item in held.items]
    if not isinstance(held, ast.Try | ast.TryStar) or step.block is not held.body:
        return []
    return [handler.type for handler in held.handlers if handler.type is not None]


def none_is_caught(tree: ast.Module, e: ast.expr) -> bool:
    found = [part for step in function_path(tree, start(e)) for part in catching(step)]
    return any(isinstance(n, ast.Name) and n.id in RAISED_BY_NONE for part in found for n in walk(part))


def asserted_before(source: str, e: ast.expr) -> Placed | None:
    found = held_before(source, e) if dotted_name(e) is not None else None
    tree, line = written_tree(source), f"assert {tree_text(e)} is not None"
    if found is None or is_asserted(tree, e, line) or changed_first(tree, e) or none_is_caught(tree, e):
        return None
    return found[0], f"{found[1]}{line}\n"


def is_stored(held: ast.stmt, e: ast.expr) -> bool:
    kept = [n for n in walk(held) if isinstance(getattr(n, "ctx", None), ast.Store | ast.Del)]
    return any(isinstance(n, ast.expr) and (start(n), end(n)) == (start(e), end(e)) for n in kept)


def kept_before(source: str, e: ast.expr, base: str) -> tuple[ast.stmt, str, str] | None:
    found = held_before(source, e) if isinstance(e, ast.Call | ast.Subscript | ast.Attribute) else None
    if found is None or is_stored(found[0], e) or steps_before(found[0], e):
        return None
    tree, (held, indent) = written_tree(source), found
    if none_is_caught(tree, e):
        return None
    path = function_path(tree, start(e))
    name = untaken(base, taken_names(tree, path[0].parent if path else tree))
    return held, name, f"{indent}{name} = {whole_text(source, e)}\n"


def named_before(source: str, e: ast.expr) -> tuple[ast.stmt, str, str] | None:
    found = kept_before(source, e, "found")
    if found is None:
        return None
    held, name, line = found
    indent = line.removesuffix(line.lstrip())
    return held, name, f"{line}{indent}assert {name} is not None\n"


def owner_before(source: str, e: ast.expr, owner: ast.expr) -> tuple[ast.stmt, str, str] | None:
    found = kept_before(source, owner, "whole")
    held = None if found is None else found[0]
    if not isinstance(held, ast.Assign | ast.AnnAssign) or held.value is None or assigned_name(held) is None:
        return None
    return found if (start(held.value), end(held.value)) == (start(e), end(e)) else None


def assigned_plainly(function: ast.AST, name: str, place: Position) -> bool:
    stores = [n for n in mentions(function, name) if not isinstance(n.ctx, ast.Load)]
    given = {s.targets[0] for s in walk(function) if isinstance(s, ast.Assign) and len(s.targets) == 1}
    if held_elsewhere(function, [], name) or any(binder_name(n) == name for n in walk(function)):
        return False
    return given.issuperset(stores) and any(start(n) < place for n in stores)


def first_mention(path: list[Step], name: str) -> ast.stmt | None:
    first = next((s for s in path[0].block[: path[0].index + 1] if mentions(s, name)), None)
    return None if first is None or not any(blocks(first)) else first


def started_as_none(source: str, place: Position, name: str) -> tuple[Placed, Placed] | None:
    path = function_path(written_tree(source), place)
    first = first_mention(path, name) if path else None
    if first is None or not assigned_plainly(path[0].parent, name, place):
        return None
    read = next((n for n in mentions(path[-1].stmt, name) if start(n) == place), None)
    checked = None if read is None else asserted_before(source, read)
    return None if checked is None else ((first, indent_of(source, first)), checked)
