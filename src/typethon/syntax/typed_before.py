import ast
import keyword
import re

from typethon.diagnostics.private_names import read_at, written_tree
from typethon.syntax.astutil import source_text, tree_text
from typethon.syntax.call_effects import Effects
from typethon.syntax.calls import calls_builtin, empty_table, method_call
from typethon.syntax.expressions import is_none, named, same_expression
from typethon.syntax.names import untaken
from typethon.syntax.rebinding import (
    Step,
    blocks,
    end,
    function_path,
    mentions,
    outside_texts,
    start,
    statement_at,
    taken_names,
)
from typethon.syntax.unconditional import always_read, changed_first, held_before, runs_first
from typethon.syntax.walk import walk

Placed = tuple[int, int, str]


def is_moved_freely(e: ast.expr) -> bool:
    call = method_call(e)
    if call is not None:
        given = [*call[0].args, *call[0].keywords]
        return call[1].attr == "get" and is_moved_freely(call[1].value) and all(map(is_plain, given))
    if isinstance(e, ast.Subscript):
        return isinstance(e.slice, ast.Constant | ast.Name | ast.UnaryOp) and is_moved_freely(e.value)
    if isinstance(e, ast.BoolOp):
        return isinstance(e.op, ast.Or) and all(map(is_plain, e.values))
    return isinstance(e, ast.Name) or (isinstance(e, ast.Attribute) and is_moved_freely(e.value))


def is_plain(e: ast.expr | ast.keyword) -> bool:
    if isinstance(e, ast.keyword):
        return False
    return isinstance(e, ast.Constant) or empty_table(e) or is_moved_freely(e)


def last_key(e: ast.expr) -> str:
    if isinstance(e, ast.BoolOp):
        return last_key(e.values[0])
    call = method_call(e)
    key = e.slice if isinstance(e, ast.Subscript) else call[0].args[0] if call is not None and call[0].args else None
    if isinstance(e, ast.Attribute):
        return e.attr
    return key.value if isinstance(key, ast.Constant) and isinstance(key.value, str) else ""


def wanted_name(e: ast.expr, word: str) -> str:
    if isinstance(e, ast.Name):
        return f"{e.id}_{word}"
    name = re.sub(r"\W+", "_", last_key(e)).strip("_").lower()
    return name if name.isidentifier() and not keyword.iskeyword(name) else word


def assigned_once(function: ast.AST, name: str) -> ast.Name | None:
    stored = [n for n in mentions(function, name) if not isinstance(n.ctx, ast.Load)]
    given = [s for s in walk(function) if isinstance(s, ast.Assign) and len(s.targets) == 1 and s.targets[0] in stored]
    target = given[0].targets[0] if len(stored) == 1 and given else None
    return target if isinstance(target, ast.Name) else None


def stands_at(source: str, place: ast.expr, e: ast.expr) -> bool:
    if place.lineno < 1:
        return False
    try:
        found = read_at(source, place.lineno, ast.get_source_segment(source, place) or "")
    except SyntaxError:
        return False
    return same_expression(found, e)


def is_same_line(s: ast.stmt, name: str, written: str, e: ast.expr) -> bool:
    if not isinstance(s, ast.AnnAssign) or s.value is None or not same_expression(s.value, e):
        return False
    return isinstance(s.target, ast.Name) and s.target.id == name and tree_text(s.annotation) == written


def is_reused(function: ast.AST, name: str, written: str, e: ast.expr) -> bool:
    stored = [n for n in mentions(function, name) if not isinstance(n.ctx, ast.Load)]
    lines = [s for s in walk(function) if isinstance(s, ast.stmt) and is_same_line(s, name, written, e)]
    return bool(stored) and len(lines) == len(stored)


def typed_already(tree: ast.Module, path: list[Step], written: str, e: ast.expr) -> str | None:
    step, effects = path[-1], Effects(tree, path[0].parent)
    for s in reversed(step.block[: step.index]):
        if not isinstance(s, ast.AnnAssign) or not isinstance(s.target, ast.Name):
            return None
        if is_same_line(s, s.target.id, written, e):
            return s.target.id
        if effects.may_change([s], e):
            return None
    return None


def tested_for_none(function: ast.AST, name: str) -> bool:
    tests = [n for n in walk(function) if isinstance(n, ast.Compare) and is_none(n.comparators[0])]
    return any(isinstance(n.left, ast.Name) and n.left.id == name for n in tests)


def tested_for_kind(function: ast.AST, name: str) -> bool:
    tests = [n for n in walk(function) if isinstance(n, ast.expr) and calls_builtin(n, "isinstance")]
    return any(isinstance(n, ast.Call) and n.args and named(n.args[0], (name,)) for n in tests)


def as_written(tree: ast.Module, e: ast.expr) -> ast.expr:
    found = (n for n in outside_texts(tree) if type(n) is type(e) and isinstance(n, ast.expr) and start(n) == start(e))
    return next((n for n in found if end(n) == end(e) and tree_text(n) == source_text(e)), e)


def typed_before(source: str, e: ast.expr, written: str, word: str) -> tuple[str, list[Placed]] | None:
    tree = written_tree(source)
    e = as_written(tree, e)
    movable = is_moved_freely(e) or (isinstance(e, ast.Call) and runs_first(source, e))
    path = function_path(tree, start(e)) if movable and stands_at(source, e, e) else []
    if not path:
        return None
    function = path[0].parent
    target = assigned_once(function, e.id) if isinstance(e, ast.Name) else None
    if target is not None and not tested_for_kind(function, target.id):
        maybe = " | None" if tested_for_none(function, target.id) and "None" not in written else ""
        return target.id, [(*end(target), f": {written}{maybe}")]
    if changed_first(tree, e):
        return None
    known = typed_already(tree, path, written, e)
    found = held_before(source, e)
    if known is not None or found is None:
        return None if known is None else (known, [])
    held, indent = found
    wanted = wanted_name(e, word)
    if wanted in taken_names(tree, function) and not is_reused(function, wanted, written, e):
        wanted = untaken(f"{wanted.removesuffix(f'_{word}')}_{word}", taken_names(tree, function))
    line = f"{indent}{wanted}: {written} = {ast.get_source_segment(source, e)}\n"
    return wanted, [(held.lineno, 0, line)]


def same_reads(source: str, e: ast.expr) -> list[ast.expr]:
    held = statement_at(source, start(e))
    if held is None:
        return []
    parts = [n for part in (always_read(held) if any(blocks(held)) else [held]) for n in walk(part)]
    same = [n for n in parts if isinstance(n, ast.expr) and same_expression(n, e)]
    read = [n for n in same if stands_at(source, n, e) and isinstance(getattr(n, "ctx", ast.Load()), ast.Load)]
    tree = written_tree(source)
    return [n for n in read if not changed_first(tree, n)]
