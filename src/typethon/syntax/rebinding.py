import ast
import builtins
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import chain, count, pairwise

from typethon.diagnostics.private_names import read_at, written_tree
from typethon.syntax.astutil import COMPOUND, source_text
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import access_path, leaves, true_constant
from typethon.syntax.imports import imports_in
from typethon.syntax.scopes import NameMap, binder_name, bound_names, names_inside, parameter_names
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import children, copied, walk

TEXT_PART = re.compile(r"\{\{|'\w*'|\"\w*\"|\.?\w+|.", re.DOTALL)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
SEQUENTIAL = (ast.Try, ast.TryStar, ast.For, ast.AsyncFor, ast.While)
LOOPS = (ast.For, ast.AsyncFor, ast.While)
LEAVES = (ast.Return, ast.Raise, ast.Continue, ast.Break)
Position = tuple[int, int]
CHANGING_METHODS = frozenset(
    "add append clear discard extend insert pop popitem remove reverse setdefault sort update".split()
)
Renames = tuple[str, list[tuple[ast.AST, str]]]


@dataclass(frozen=True)
class Step:
    parent: ast.AST
    block: list[ast.stmt]
    index: int

    @property
    def stmt(self) -> ast.stmt:
        return self.block[self.index]


@dataclass(frozen=True)
class Bound:
    target: ast.Name
    scope: Sequence[ast.AST]
    later: Sequence[ast.AST] = ()


def start(node: ast.expr | ast.stmt | ast.arg | ast.pattern) -> Position:
    return node.lineno, node.col_offset


def end(node: ast.expr | ast.stmt) -> Position:
    return node.end_lineno or node.lineno, node.end_col_offset or node.col_offset


def is_written(source: str, e: ast.expr) -> bool:
    found = (n for n in outside_texts(written_tree(source)) if isinstance(n, ast.expr) and type(n) is type(e))
    return any(start(n) == start(e) and end(n) == end(e) for n in found)


def blocks(node: ast.AST) -> Iterator[list[ast.stmt]]:
    for _, value in ast.iter_fields(node):
        if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
            yield value
        elif isinstance(value, list):
            yield from (part.body for part in value if isinstance(part, ast.ExceptHandler | ast.match_case))


def path_to(node: ast.AST, place: Position) -> list[Step]:
    for block in blocks(node):
        for i, stmt in enumerate(block):
            if start(stmt) <= place < end(stmt):
                return [Step(node, block, i), *path_to(stmt, place)]
    return []


def statement_at(source: str, place: Position) -> ast.stmt | None:
    path = path_to(written_tree(source), place)
    return path[-1].stmt if path else None


def function_path(tree: ast.Module, place: Position) -> list[Step]:
    path = path_to(tree, place)
    inner = [i for i, step in enumerate(path) if isinstance(step.parent, ast.FunctionDef | ast.AsyncFunctionDef)]
    return path[inner[-1] :] if inner else []


def mentions(node: ast.AST, name: str) -> list[ast.Name]:
    return [n for n in walk(node) if isinstance(n, ast.Name) and n.id == name]


def binds_first(stmts: list[ast.stmt], name: str) -> bool:
    first = next((s for s in stmts if mentions(s, name)), None)
    if not isinstance(first, ast.Assign) or mentions(first.value, name):
        return False
    return any(isinstance(t, ast.Name) and t.id == name for t in first.targets)


def carried_around(loop: ast.AST, moved: set[ast.Name], name: str) -> bool:
    if not isinstance(loop, ast.For | ast.AsyncFor | ast.While) or moved.issuperset(mentions(loop, name)):
        return False
    if isinstance(loop, ast.While):
        return bool(mentions(loop.test, name)) or not binds_first(loop.body, name)
    return not mentions(loop.target, name) and not binds_first(loop.body, name)


def reads_late(function: ast.AST) -> Iterator[ast.AST]:
    read_there = {a for n in walk(function) if isinstance(n, ast.Call) for a in n.args}
    for n in walk(function):
        if isinstance(n, FUNCTIONS) and n is not function:
            yield n
        elif isinstance(n, ast.GeneratorExp) and n not in read_there:
            yield from (part for part in walk(n) if part not in {*walk(n.generators[0].iter)})


def held_elsewhere(function: ast.AST, tail: Sequence[ast.AST], name: str) -> bool:
    inside = {n for s in tail for n in walk(s)}
    named = [n for n in walk(function) if isinstance(n, ast.Global | ast.Nonlocal) and name in n.names]
    caught = [n for n in inside if binder_name(n) == name or (isinstance(n, ast.arg) and n.arg == name)]
    closures = [part for part in reads_late(function) if part not in inside]
    return bool(named or caught) or any(mentions(f, name) for f in closures)


def renamed(node: ast.expr, name: str, new: str) -> ast.expr:
    return NameMap({name: new}).visit(copied(node))


def fields_renamed(text: str, name: str, new: str) -> str:
    out, depth = "", 0
    for found in TEXT_PART.finditer(text):
        part = found.group()
        if part != "{{" or depth:
            depth += part.count("{") - (part == "}" and depth > 0)
        out += new if depth and part == name else part
    return out


def reads_as(source: str, at: ast.expr, text: str, wanted: ast.expr) -> bool:
    try:
        made = read_at(source, at.lineno, f"({text})")
    except SyntaxError:
        return False
    return ast.dump(made) == ast.dump(wanted)


def text_renamed(source: str, node: ast.JoinedStr, name: str, new: str) -> str | None:
    text = fields_renamed(ast.get_source_segment(source, node) or "", name, new)
    return text if reads_as(source, node, text, renamed(node, name, new)) else None


def outside_texts(node: ast.AST) -> Iterator[ast.AST]:
    yield node
    if not isinstance(node, ast.JoinedStr):
        for part in children(node):
            yield from outside_texts(part)


def module_names(tree: ast.Module) -> set[str]:
    bound = [{s.name} if defines(s) else bound_names(s) for s in tree.body]
    return {i.local for i in imports_in(tree)}.union(*bound)


def taken_names(tree: ast.Module, scope: ast.AST) -> set[str]:
    inside = bound_names(scope) | names_inside(scope) | {n.id for n in walk(scope) if isinstance(n, ast.Name)}
    return inside | module_names(tree) | set(dir(builtins))


def unused_name(tree: ast.Module, scope: ast.AST, name: str, word: str) -> str:
    taken = taken_names(tree, scope)
    wanted = f"{name.removesuffix('_' + word)}_{word}"
    return next(n for n in chain([wanted], (f"{wanted}_{k}" for k in count(2))) if n not in taken)


def bound_before_use(stmts: list[ast.stmt], name: str) -> bool:
    for s in stmts:
        if binds_first([s], name):
            return True
        inner = list(blocks(s))
        given = mentions(s.target, name) if isinstance(s, ast.For | ast.AsyncFor) else []
        read = (
            set(mentions(s, name)) - set(given) - {n for block in inner for part in block for n in mentions(part, name)}
        )
        if read or not all(bound_before_use(block, name) for block in ([] if given else inner)):
            return False
        if given and any(mentions(part, name) for part in getattr(s, "orelse", [])):
            return False
    return True


def bound_once(target: ast.AST | None, name: str) -> ast.Name | None:
    found = mentions(target, name) if isinstance(target, ast.Name | ast.Tuple) else []
    return found[0] if len(found) == 1 and isinstance(found[0].ctx, ast.Store) else None


def bound_by_loop(loop: ast.For | ast.AsyncFor, tail: list[ast.stmt], name: str) -> Bound | None:
    target = bound_once(loop.target, name)
    later = [*loop.orelse, *tail]
    return Bound(target, loop.body, later) if target is not None and bound_before_use(later, name) else None


def bound_by_with(stmt: ast.With | ast.AsyncWith, tail: list[ast.stmt], name: str) -> Bound | None:
    held = [(i, item.optional_vars) for i, item in enumerate(stmt.items)]
    found = [(i, t) for i, t in held if isinstance(t, ast.Name) and t.id == name]
    if len(found) != 1:
        return None
    i, target = found[0]
    return Bound(target, [*stmt.items[i + 1 :], *stmt.body, *tail])


def bound_at(step: Step, name: str) -> Bound | None:
    stmt, tail = step.stmt, step.block[step.index + 1 :]
    if isinstance(stmt, ast.For | ast.AsyncFor):
        return bound_by_loop(stmt, tail, name)
    if isinstance(stmt, ast.With | ast.AsyncWith):
        return bound_by_with(stmt, tail, name)
    targets = stmt.targets if isinstance(stmt, ast.Assign) else [getattr(stmt, "target", None)]
    target = bound_once(targets[0], name) if len(targets) == 1 else None
    return None if target is None else Bound(target, tail)


def read_later(path: list[Step], left: list[ast.Name], name: str) -> bool:
    for step, inner in pairwise(path):
        beside = {n for part in inner.block for n in mentions(part, name)}
        if isinstance(step.stmt, SEQUENTIAL) and any(n in mentions(step.stmt, name) and n not in beside for n in left):
            return True
    return not all(bound_before_use(step.block[step.index + 1 :], name) for step in path[:-1])


def last_used(source: str, place: Position, name: str) -> bool:
    path = function_path(ast.parse(source), place)
    if not path or not isinstance(path[-1].stmt, ast.Expr) or start(path[-1].stmt) != place:
        return False
    function, last = path[0].parent, path[-1]
    given = isinstance(function, FUNCTIONS) and name in parameter_names(function.args)
    if given or held_elsewhere(function, [], name):
        return False
    left = [n for n in mentions(function, name) if start(n) > end(last.stmt)]
    carried = any(carried_around(step.parent, set(), name) for step in path)
    after = bound_before_use(last.block[last.index + 1 :], name)
    return after and not carried and not read_later(path, left, name)


def leaves_try(s: ast.stmt, body: list[ast.stmt]) -> bool:
    if not isinstance(s, ast.Try) or s.body is not body or s.finalbody:
        return False
    return all(isinstance(h.body[-1], LEAVES) for h in s.handlers)


def leaves_loop(s: ast.stmt, scope: Sequence[ast.AST]) -> bool:
    inside = {n for part in scope for n in walk(part)}
    ends = [n for n in walk(s) if isinstance(n, ast.Break)]
    return isinstance(s, ast.While) and true_constant(s.test) and bool(ends) and inside.issuperset(ends)


def reached_from(path: list[Step], bound: Bound) -> Bound:
    scope, kept = [*bound.scope], [*bound.later]
    for step, inner in reversed([*pairwise(path)]):
        if isinstance(step.stmt, ast.Try) and leaves_try(step.stmt, inner.block):
            scope += step.stmt.orelse
            kept += step.stmt.handlers if inner is path[-1] and inner.stmt is inner.block[-1] else []
        elif not isinstance(step.stmt, LOOPS):
            continue
        elif not leaves_loop(step.stmt, scope):
            break
        scope += step.block[step.index + 1 :]
    return Bound(bound.target, scope, kept)


def moved_names(path: list[Step], name: str) -> list[ast.AST] | None:
    last, function = path[-1], path[0].parent
    found = bound_at(last, name)
    bound = None if found is None else reached_from(path, found)
    if bound is None or bound.target.id != name or held_elsewhere(function, bound.scope, name):
        return None
    moved = {bound.target, *(n for s in bound.scope for n in mentions(s, name))}
    after = [n for n in mentions(function, name) if start(n) > end(bound.target)]
    kept = {n for s in [last.stmt, *bound.later] for n in mentions(s, name)}
    left = [n for n in after if n not in moved and n not in kept]
    if (left and read_later(path, left, name)) or any(carried_around(step.parent, moved, name) for step in path):
        return None
    return [bound.target, *written_in(bound.scope, name)]


def written_in(stmts: Sequence[ast.AST], name: str) -> list[ast.AST]:
    parts = [n for s in stmts for n in outside_texts(s)]
    held = {n for n in parts if isinstance(n, ast.JoinedStr) and mentions(n, name)}
    return [n for n in parts if n in held or (isinstance(n, ast.Name) and n.id == name)]


def renames(source: str, nodes: list[ast.AST], name: str, new: str) -> Renames | None:
    texts = [text_renamed(source, n, name, new) if isinstance(n, ast.JoinedStr) else new for n in nodes]
    if None in texts:
        return None
    return new, [(n, t) for n, t in zip(nodes, texts, strict=True) if t is not None]


def rebound(source: str, place: Position, name: str, word: str) -> Renames | None:
    tree = written_tree(source)
    path = function_path(tree, place)
    moved = moved_names(path, name) if path else None
    return None if moved is None else renames(source, moved, name, unused_name(tree, path[0].parent, name, word))


def read_before(source: str, place: Position, name: str) -> bool:
    path = function_path(ast.parse(source), place)
    held = mentions(path[0].parent, name) if path else []
    return any(isinstance(n.ctx, ast.Load) and start(n) < place for n in held)


def restarted(source: str, place: Position, name: str, word: str) -> tuple[Renames, ast.stmt] | None:
    tree = written_tree(source)
    path = function_path(tree, place)
    if not path or held_elsewhere(path[0].parent, path[0].block, name):
        return None
    body = path[0].block[is_docstring(path[0].block[0]) :]
    found = renames(source, written_in(body, name), name, unused_name(tree, path[0].parent, name, word))
    return None if found is None else (found, body[0])


def stands_alone(text: str) -> bool:
    try:
        ast.parse(text, mode="eval")
    except SyntaxError:
        return False
    return True


def whole_text(source: str, e: ast.expr) -> str:
    text = ast.get_source_segment(source, e) or ""
    bare = isinstance(e, ast.Tuple) and bool(e.elts) and start(e) == start(e.elts[0])
    return f"({text})" if bare or isinstance(e, COMPOUND) or not stands_alone(text) else text


def filled_when_none(source: str, place: Position, name: str) -> tuple[ast.If, str, Renames] | None:
    tree = written_tree(source)
    path = function_path(tree, place)
    test = path[-2].stmt if len(path) > 1 else None
    given = path[-1].stmt if path else None
    if not isinstance(test, ast.If) or len(test.body) != 1 or test.orelse or not isinstance(given, ast.Assign):
        return None
    tail = path[-2].block[path[-2].index + 1 :]
    outside = [n for n in mentions(path[0].parent, name) if start(n) > end(test) and n not in names_of(tail, name)]
    if source_text(test.test) != f"{name} is None" or outside or held_elsewhere(path[0].parent, tail, name):
        return None
    new = unused_name(tree, path[0].parent, name, "new")
    found = renames(source, written_in(tail, name), name, new)
    value = whole_text(source, given.value)
    looped = any(carried_around(step.parent, names_of([test, *tail], name), name) for step in path)
    return None if found is None or looped else (test, f"{new} = {value} if {name} is None else {name}", found)


def names_of(stmts: Sequence[ast.AST], name: str) -> set[ast.Name]:
    return {n for s in stmts for n in mentions(s, name)}


def changed_or_kept(source: str, place: Position, name: str) -> bool:
    path = function_path(written_tree(source), place)
    return any(changes(n, name) or keeps(n, name) for n in walk(path[0].parent)) if path else False


def changes(node: ast.AST, name: str) -> bool:
    if isinstance(node, ast.Attribute | ast.Subscript):
        called = isinstance(node, ast.Attribute) and node.attr in CHANGING_METHODS
        return (called or not isinstance(node.ctx, ast.Load)) and access_path(node)[0] in mentions(node, name)
    return isinstance(node, ast.AugAssign) and node.target in mentions(node, name)


def keeps(node: ast.AST, name: str) -> bool:
    held = node.value if isinstance(node, ast.Return | ast.Yield) else None
    if isinstance(node, ast.Assign) and not isinstance(node.targets[0], ast.Name):
        held = node.value
    return held is not None and any(isinstance(e, ast.Name) and e.id == name for e in leaves(held))
