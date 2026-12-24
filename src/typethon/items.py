import ast
import re
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import FILE_START, Diagnostic
from typethon.syntax.astutil import (
    assigned_value,
    called_name,
    defines,
    method_call,
    plain_names,
    read_names,
    stored_places,
    string_literal,
)
from typethon.syntax.imports import imported_by
from typethon.syntax.walk import walk
from typethon.validate.exports import declares_exports
from typethon.validate.syntax import annotations, is_main_guard

IDENTIFIER = re.compile(r"[A-Za-z_]\w*")
WEB_OBJECTS = {"FastAPI", "APIRouter"}


@dataclass(frozen=True)
class Item:
    first: int
    last: int
    file: int | None
    defines: frozenset[str]
    mentions: frozenset[str]
    kept: bool
    web: bool
    binds: bool

    def holds(self, d: Diagnostic) -> bool:
        return d.span.file == self.file and self.first <= d.span.line <= self.last


def targets_of(node: ast.stmt) -> list[ast.expr]:
    return node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []


def defined_by(node: ast.stmt) -> set[str]:
    if defines(node):
        return {node.name}
    if isinstance(node, ast.Import | ast.ImportFrom):
        return {i.local for i in imported_by(node)}
    return set(plain_names(stored_places(targets_of(node))))


def tokens(nodes: list[ast.expr]) -> set[str]:
    texts = [string_literal(n) for e in nodes for n in walk(e) if isinstance(n, ast.expr)]
    return {token for text in texts if text is not None for token in IDENTIFIER.findall(text)}


def mentioned_by(node: ast.stmt) -> set[str]:
    listed = [node.value] if isinstance(node, ast.Assign | ast.AnnAssign) and declares_exports(node) else []
    return read_names(node) | tokens([*annotations(node), *(e for e in listed if e is not None)])


def makes_web_object(node: ast.stmt) -> bool:
    value = assigned_value(node)
    called_on = None if value is None else method_call(value)
    name = called_on[1].attr if called_on is not None else called_name(value) if value is not None else None
    return name in WEB_OBJECTS


def item_of(node: ast.stmt) -> Item:
    first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
    future = isinstance(node, ast.ImportFrom) and node.module == "__future__"
    web = makes_web_object(node)
    return Item(
        first,
        node.end_lineno or node.lineno,
        getattr(node, "file", None),
        frozenset(defined_by(node)),
        frozenset(mentioned_by(node)),
        is_main_guard(node) or future or web,
        web,
        isinstance(node, ast.Import | ast.ImportFrom | ast.Assign | ast.AnnAssign),
    )


def writes_type(d: Diagnostic) -> bool:
    return d.code is Code.MISSING_ANNOTATION and d.fix is not None and bool(d.fix.edits)


class Items:
    def __init__(self, tree: ast.Module) -> None:
        self.items = [item_of(node) for node in tree.body]

    def owner(self, d: Diagnostic) -> int | None:
        if d.span == FILE_START:
            return None
        for i, item in enumerate(self.items):
            if item.holds(d):
                return None if item.kept else i
        return None

    def follow_ups(self, found: list[Diagnostic], dropped: set[int]) -> list[Diagnostic]:
        gone = self.gone(dropped)
        said = {name for i in dropped for name in self.items[i].mentions}
        webs = [item for item in self.items if item.web and (item.mentions & gone or item.defines & said)]
        owners = {self.owner(d) for d in found}
        failed = {i for i in owners if i is not None and self.items[i].binds}
        users = [self.items[i] for i in self.users_of(self.defined(failed), failed)]
        return [d for d in found if not writes_type(d) and any(item.holds(d) for item in [*webs, *users])]

    def users_of(self, names: set[str], beside: set[int]) -> list[int]:
        return [i for i, item in enumerate(self.items) if i not in beside and item.mentions & names]

    def doomed(self, found: list[Diagnostic], dropped: set[int], refused: set[str]) -> set[int] | None:
        owners = [self.owner(d) for d in found]
        if not owners or None in owners:
            return None
        named = {i for i, item in enumerate(self.items) if item.defines and item.defines <= refused}
        grown = self.closure(dropped | named | {i for i in owners if i is not None})
        return grown if grown != dropped else None

    def gone(self, dropped: set[int]) -> set[str]:
        alive = set().union(*(item.defines for i, item in enumerate(self.items) if i not in dropped))
        return self.defined(dropped) - alive

    def defined(self, items: set[int]) -> set[str]:
        return {name for i in items for name in self.items[i].defines}

    def closure(self, dropped: set[int]) -> set[int]:
        while True:
            gone = self.gone(dropped)
            users = {i for i in self.users_of(gone, dropped) if not self.items[i].kept}
            if not users:
                return dropped
            dropped = dropped | users
