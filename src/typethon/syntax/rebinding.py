import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import chain, count

from typethon.syntax.astutil import is_docstring
from typethon.syntax.scopes import NameMap, binder_name, names_inside
from typethon.syntax.walk import children, copied, walk

TEXT_PART = re.compile(r"\{\{|'\w*'|\"\w*\"|\.?\w+|.", re.DOTALL)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
Position = tuple[int, int]
Renames = tuple[str, list[tuple[ast.AST, str]]]


@dataclass(frozen=True)
class Step:
    parent: ast.AST
    block: list[ast.stmt]
    index: int

    @property
    def stmt(self) -> ast.stmt:
        return self.block[self.index]


def start(node: ast.expr | ast.stmt) -> Position:
    return node.lineno, node.col_offset


def end(node: ast.expr | ast.stmt) -> Position:
    return node.end_lineno or node.lineno, node.end_col_offset or node.col_offset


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


def held_elsewhere(function: ast.AST, tail: list[ast.stmt], name: str) -> bool:
    inside = {n for s in tail for n in walk(s)}
    named = [n for n in walk(function) if isinstance(n, ast.Global | ast.Nonlocal) and name in n.names]
    caught = [n for n in inside if binder_name(n) == name or (isinstance(n, ast.arg) and n.arg == name)]
    closures = [f for f in walk(function) if isinstance(f, FUNCTIONS) and f is not function and f not in inside]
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


def text_renamed(source: str, node: ast.JoinedStr, name: str, new: str) -> str | None:
    text = fields_renamed(ast.get_source_segment(source, node) or "", name, new)
    try:
        made = ast.parse(f"({text})", mode="eval").body
    except SyntaxError:
        return None
    return text if ast.dump(made) == ast.dump(renamed(node, name, new)) else None


def outside_texts(node: ast.AST) -> Iterator[ast.AST]:
    yield node
    if not isinstance(node, ast.JoinedStr):
        for part in children(node):
            yield from outside_texts(part)


def unused_name(tree: ast.Module, name: str, word: str) -> str:
    taken, wanted = names_inside(tree), f"{name.removesuffix('_' + word)}_{word}"
    return next(n for n in chain([wanted], (f"{wanted}_{k}" for k in count(2))) if n not in taken)


def moved_names(path: list[Step], name: str) -> list[ast.AST] | None:
    last, function = path[-1], path[0].parent
    tail = last.block[last.index + 1 :]
    targets = last.stmt.targets if isinstance(last.stmt, ast.Assign) else [getattr(last.stmt, "target", None)]
    target = targets[0]
    if len(targets) != 1 or not isinstance(target, ast.Name) or target.id != name:
        return None
    if held_elsewhere(function, tail, name):
        return None
    moved = {target, *(n for s in tail for n in mentions(s, name))}
    after = [n for n in mentions(function, name) if start(n) > end(target)]
    left = [n for n in after if n not in moved and n not in mentions(last.stmt, name)]
    if left or any(carried_around(step.parent, moved, name) for step in path):
        return None
    return [target, *written_in(tail, name)]


def written_in(stmts: list[ast.stmt], name: str) -> list[ast.AST]:
    parts = [n for s in stmts for n in outside_texts(s)]
    held = {n for n in parts if isinstance(n, ast.JoinedStr) and mentions(n, name)}
    return [n for n in parts if n in held or (isinstance(n, ast.Name) and n.id == name)]


def renames(source: str, tree: ast.Module, nodes: list[ast.AST], name: str, word: str) -> Renames | None:
    new = unused_name(tree, name, word)
    texts = [text_renamed(source, n, name, new) if isinstance(n, ast.JoinedStr) else new for n in nodes]
    if None in texts:
        return None
    return new, [(n, t) for n, t in zip(nodes, texts, strict=True) if t is not None]


def rebound(source: str, place: Position, name: str, word: str) -> Renames | None:
    tree = ast.parse(source)
    path = function_path(tree, place)
    moved = moved_names(path, name) if path else None
    return None if moved is None else renames(source, tree, moved, name, word)


def restarted(source: str, place: Position, name: str, word: str) -> tuple[Renames, Position] | None:
    tree = ast.parse(source)
    path = function_path(tree, place)
    if not path or held_elsewhere(path[0].parent, path[0].block, name):
        return None
    body = path[0].block[is_docstring(path[0].block[0]) :]
    found = renames(source, tree, written_in(body, name), name, word)
    return None if found is None else (found, start(body[0]))
