import ast
import os
import sys
from collections import Counter
from collections.abc import Callable
from importlib import import_module
from operator import eq, ge, gt, le, lt, ne
from typing import Any

from typethon.middle.library import Libraries
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import dotted_name
from typethon.syntax.imports import Imported, imported_by
from typethon.syntax.names import is_store
from typethon.syntax.statements import assigned_name, assigned_value, caught_classes
from typethon.syntax.walk import Transformer, walk
from typethon.validate.imports import provided_modules

CHECKING = "TYPE_CHECKING"
MISSING = ("ImportError", "ModuleNotFoundError")
FACTS: dict[str, object] = {
    "sys.version_info": tuple(sys.version_info),
    "sys.version_info.major": sys.version_info.major,
    "sys.version_info.minor": sys.version_info.minor,
    "sys.implementation.name": sys.implementation.name,
    "sys.platform": sys.platform,
    "os.name": os.name,
}
COMPARED: dict[type[ast.cmpop], Callable[[Any, Any], bool]] = {
    ast.Eq: eq,
    ast.NotEq: ne,
    ast.Lt: lt,
    ast.LtE: le,
    ast.Gt: gt,
    ast.GtE: ge,
}


def is_type_checking(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == CHECKING) or dotted_name(test) == f"typing.{CHECKING}"


def literal(e: ast.expr) -> object:
    try:
        return ast.literal_eval(e)
    except ValueError:
        return None


def fact(e: ast.expr) -> object:
    path = dotted_name(e)
    if path in FACTS:
        return FACTS[path]
    if isinstance(e, ast.Subscript) and dotted_name(e.value) == "sys.version_info":
        return part_of_version(e.slice)
    return None


def part_of_version(index: ast.expr) -> object:
    version = tuple(sys.version_info)
    if isinstance(index, ast.Slice):
        end = literal(index.upper) if index.upper is not None else None
        return version[:end] if index.lower is None and index.step is None and isinstance(end, int) else None
    at = literal(index)
    return version[at] if isinstance(at, int) and -len(version) <= at < len(version) else None


def compared(e: ast.Compare) -> bool | None:
    held = fact(e.left)
    if held is None or len(e.ops) != 1:
        return None
    other, op = literal(e.comparators[0]), type(e.ops[0])
    if op in (ast.In, ast.NotIn) and isinstance(other, tuple | list | set):
        return (held in other) is (op is ast.In)
    alike = type(other) is type(held)
    return COMPARED[op](held, other) if alike and op in COMPARED else None


def tested_text(e: ast.Call) -> bool | None:
    held = fact(e.func.value) if isinstance(e.func, ast.Attribute) and e.func.attr == "startswith" else None
    given = literal(e.args[0]) if len(e.args) == 1 and not e.keywords else None
    return held.startswith(given) if isinstance(held, str) and isinstance(given, str) else None


class Decided(Transformer):
    def __init__(self, tree: ast.Module, libraries: Libraries, is_project: Callable[[str | None], bool]) -> None:
        self.libraries = libraries
        self.is_project = is_project
        self.modules = provided_modules(libraries)
        self.stored = Counter(n.id for n in walk(tree) if is_store(n))
        self.known: dict[str, bool] = {}

    def run(self, tree: ast.Module) -> None:
        body: list[ast.stmt] = []
        for node in tree.body:
            made = self.visit(node)
            body += made if isinstance(made, list) else [made]
            name, value = assigned_name(node), assigned_value(node)
            if name is not None and self.stored[name] == 1 and isinstance(value, ast.Constant):
                self.remember(name, value.value)
        tree.body = body or tree.body

    def remember(self, name: str, value: object) -> None:
        if isinstance(value, bool):
            self.known[name] = value

    def answer(self, e: ast.expr) -> bool | None:
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
            inner = self.answer(e.operand)
            return None if inner is None else not inner
        if isinstance(e, ast.BoolOp):
            return self.joined([self.answer(v) for v in e.values], isinstance(e.op, ast.Or))
        if isinstance(e, ast.Compare):
            return compared(e)
        if isinstance(e, ast.Call):
            return tested_text(e)
        return self.known.get(e.id) if isinstance(e, ast.Name) else None

    def joined(self, answers: list[bool | None], ends: bool) -> bool | None:
        if ends in answers:
            return ends
        return None if None in answers else not ends

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        answer = compared(node)
        return node if answer is None else placed(ast.Constant(answer), node)

    def visit_IfExp(self, node: ast.IfExp) -> ast.expr:
        answer = self.answer(node.test)
        self.generic_visit(node)
        return node if answer is None else node.body if answer else node.orelse

    def visit_If(self, node: ast.If) -> ast.stmt | list[ast.stmt]:
        if is_type_checking(node.test):
            return self.for_types(node)
        answer = self.answer(node.test)
        self.generic_visit(node)
        if answer is None:
            return node
        return (node.body if answer else node.orelse) or placed(ast.Pass(), node)

    def for_types(self, node: ast.If) -> ast.stmt | list[ast.stmt]:
        rest = [made for s in node.orelse for made in self.each(s)]
        if not rest:
            return node
        imports: list[ast.stmt] = [s for s in node.body if isinstance(s, ast.Import | ast.ImportFrom)]
        node.body, node.orelse = imports, []
        return [node, *rest] if imports else rest

    def each(self, s: ast.stmt) -> list[ast.stmt]:
        made = self.visit(s)
        return made if isinstance(made, list) else [made]

    def available(self, i: Imported) -> bool:
        if self.is_project(i.module):
            return True
        if i.module not in self.modules:
            return False
        standard = i.module.partition(".")[0] in sys.stdlib_module_names
        return i.whole or not standard or hasattr(import_module(i.module), i.name)

    def visit_Try(self, node: ast.Try) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        imports = [i for s in node.body for i in imported_by(s)]
        only = all(isinstance(s, ast.Import | ast.ImportFrom) for s in node.body) and not node.finalbody
        caught = [name for h in node.handlers for e in caught_classes(h) if (name := dotted_name(e)) is not None]
        if not only or len(node.handlers) != 1 or not caught or not set(caught) <= set(MISSING):
            return node
        if all(map(self.available, imports)):
            return [*node.body, *node.orelse]
        return node.handlers[0].body


def decide(tree: ast.Module, libraries: Libraries, is_project: Callable[[str | None], bool]) -> None:
    Decided(tree, libraries, is_project).run(tree)
