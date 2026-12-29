import ast
import copy
import sys
from collections.abc import Callable, Container, Iterable, Iterator
from dataclasses import dataclass
from typing import Any, TypeVar, cast

from typethon.diagnostics.errors import CompileError, Diagnostics

T = TypeVar("T")


@dataclass(frozen=True)
class Written:
    node: ast.AST


SHARED = (str, int, float, bool, bytes, type(None), ast.Load, ast.Store, ast.Del, Written)
WITHOUT_NODES = frozenset(
    {"ctx", "id", "attr", "name", "arg", "kind", "type_comment", "level", "module", "conversion"}
    | {"simple", "is_async", "asname", "lineno"}
)
NAMED: dict[type[ast.AST], set[str]] = {
    ast.ExceptHandler: {"name"},
    ast.Constant: {"value", "kind"},
    **{kind: {"name", "rest"} for kind in (ast.MatchStar, ast.MatchAs, ast.MatchMapping)},
    **({ast.TypeAlias: set()} if sys.version_info >= (3, 12) else {}),
}
SIMPLE = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return, ast.Raise, ast.Assert, ast.Delete)
PARTS: dict[type[ast.AST], tuple[str, ...]] = {}


def parts_of(kind: type[ast.AST]) -> tuple[str, ...]:
    found = PARTS.get(kind)
    if found is None:
        skipped = NAMED.get(kind, WITHOUT_NODES)
        found = PARTS[kind] = tuple(name for name in kind._fields if name not in skipped)
    return found


def add_children(node: ast.AST, names: tuple[str, ...], found: list[ast.AST]) -> None:
    held = node.__dict__
    for name in names:
        value = held.get(name)
        if value.__class__ is list:
            for item in value:
                if isinstance(item, ast.AST):
                    found.append(item)
        elif isinstance(value, ast.AST):
            found.append(value)


def children(node: ast.AST) -> list[ast.AST]:
    found: list[ast.AST] = []
    add_children(node, parts_of(node.__class__), found)
    return found


def walk(node: ast.AST) -> Iterator[ast.AST]:
    todo = [node]
    for found in todo:
        names = PARTS.get(found.__class__)
        if names is None:
            names = parts_of(found.__class__)
        if names:
            add_children(found, names, todo)
        yield found


def copied(value: T, kept: Container[int] = ()) -> T:
    return copy_of(value, kept, {})


def copy_of(value: T, kept: Container[int], made: dict[int, ast.AST]) -> T:
    if isinstance(value, ast.AST):
        if id(value) in kept:
            return value
        twin = made.get(id(value))
        if twin is None:
            twin = made[id(value)] = value.__class__.__new__(value.__class__)
            for name, held in vars(value).items():
                twin.__dict__[name] = held if held.__class__ in SHARED else copy_of(held, kept, made)
        return cast(T, twin)
    if value.__class__ is list:
        return cast(T, [copy_of(item, kept, made) for item in cast(list[object], value)])
    return copy.deepcopy(value)


class Visitor(ast.NodeVisitor):
    by_kind: dict[type[ast.AST], str | None]

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        cls.by_kind = {}

    def method_of(self, kind: type[ast.AST]) -> str | None:
        name = f"visit_{kind.__name__}"
        self.by_kind[kind] = found = name if hasattr(self, name) else None
        return found

    def visit(self, node: ast.AST) -> Any:  # noqa: ANN401
        kind = node.__class__
        name = self.by_kind[kind] if kind in self.by_kind else self.method_of(kind)
        return self.generic_visit(node) if name is None else getattr(self, name)(node)

    def generic_visit(self, node: ast.AST) -> Any:  # noqa: ANN401
        for child in children(node):
            self.visit(child)
        return None


class Transformer(Visitor, ast.NodeTransformer):
    recorder: Diagnostics | None = None

    def visit_step(self, node: ast.AST) -> object:
        if self.recorder is None or not isinstance(node, SIMPLE):
            return self.visit(node)
        try:
            return self.visit(node)
        except CompileError as e:
            self.recorder.record(e)
            return node

    def generic_visit(self, node: ast.AST) -> ast.AST:
        held = node.__dict__
        for name in parts_of(node.__class__):
            old = held.get(name)
            if old.__class__ is list:
                old[:] = visited(old, self.visit_step)
            elif isinstance(old, ast.AST):
                new = self.visit(old)
                if new is None:
                    delattr(node, name)
                elif new is not old:
                    setattr(node, name, new)
        return node


def visited(nodes: list[ast.AST], visit: Callable[[ast.AST], object]) -> list[object]:
    kept: list[object] = []
    for node in nodes:
        made = visit(node) if isinstance(node, ast.AST) else node
        if isinstance(made, ast.AST) or not isinstance(node, ast.AST):
            kept.append(made)
        elif made is not None:
            kept.extend(cast(Iterable[object], made))
    return kept


def visit_items(tree: ast.Module, visitor: Transformer, errors: Diagnostics) -> None:
    visitor.recorder = errors
    known, body = len(errors.found), list[object]()
    for stmt in tree.body:
        made: list[object] = [stmt]
        with errors.within():
            made = visited([stmt], visitor.visit)
        body += made
    tree.body = cast(list[ast.stmt], body)
    errors.settle_after(known, tree)


def check_items(tree: ast.Module, check: Callable[[ast.stmt], object], errors: Diagnostics) -> None:
    known = len(errors.found)
    for stmt in tree.body:
        with errors.within():
            check(stmt)
    errors.settle_after(known, tree)


def nodes_in(trees: Iterable[ast.AST]) -> list[ast.AST]:
    return [n for tree in trees for n in walk(tree)]


def own_nodes(node: ast.AST) -> list[ast.AST]:
    found: list[ast.AST] = []
    for child in children(node):
        found.append(child)
        if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            found += own_nodes(child)
    return found


def parents_in(node: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in walk(node) for child in children(parent)}
