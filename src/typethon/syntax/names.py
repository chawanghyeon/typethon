import ast
import re
from collections.abc import Collection, Container, Iterable, Mapping
from typing import TypeGuard, TypeVar

from typethon.syntax.walk import own_nodes, walk

IDENTIFIER = re.compile(r"[^\W\d]\w*")
T = TypeVar("T")


def read_as(nodes: Iterable[ast.AST], name: str) -> list[ast.Name]:
    return [n for n in nodes if isinstance(n, ast.Name) and n.id == name]


def names_of(nodes: Iterable[ast.AST], name: str) -> list[ast.Name]:
    return [n for node in nodes for n in read_as(walk(node), name)]


def is_store(n: ast.AST) -> TypeGuard[ast.Name]:
    return isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)


def own_stores(node: ast.AST) -> set[str]:
    return {n.id for n in own_nodes(node) if is_store(n)}


def attributes_in(node: ast.AST) -> set[str]:
    return {n.attr for n in walk(node) if isinstance(n, ast.Attribute)}


def untaken(name: str, taken: set[str]) -> str:
    while name in taken:
        name += "_"
    taken.add(name)
    return name


def plain_names(nodes: Iterable[ast.AST]) -> list[str]:
    return [n.id for n in nodes if isinstance(n, ast.Name)]


def free_name(e: ast.AST, taken: Container[str]) -> TypeGuard[ast.Name]:
    return isinstance(e, ast.Name) and e.id not in taken


def free_attribute(e: ast.AST, taken: Container[str]) -> TypeGuard[ast.Attribute]:
    return isinstance(e, ast.Attribute) and e.attr not in taken


def rebound_name(n: ast.AST) -> TypeGuard[ast.Name]:
    return isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)


def stored_attributes(node: ast.AST) -> list[ast.Attribute]:
    return [n for n in walk(node) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)]


def without_names(values: Mapping[str, T], names: Collection[str]) -> dict[str, T]:
    return {name: value for name, value in values.items() if name not in names}


def loaded_names(node: ast.AST) -> set[str]:
    return {n.id for n in walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def names_within(node: ast.AST) -> list[ast.Name]:
    return [n for n in walk(node) if isinstance(n, ast.Name)]


def texts_in(nodes: Iterable[ast.AST]) -> set[str]:
    held = [n.value for node in nodes for n in walk(node) if isinstance(n, ast.Constant)]
    return {value for value in held if isinstance(value, str)}


def identifiers(text: str) -> list[str]:
    return IDENTIFIER.findall(text)


def read_names(e: ast.AST) -> set[str]:
    return {n.id for n in walk(e) if isinstance(n, ast.Name)}


def read_outside(nodes: Iterable[ast.AST], places: Container[ast.AST]) -> set[str]:
    read = (n for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load))
    return {n.id for n in read if n not in places}


def typed_names(nodes: Iterable[ast.AST]) -> set[str]:
    return {n.target.id for n in nodes if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}


def is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def stores_among(nodes: list[ast.AST]) -> list[ast.Name | ast.Attribute]:
    return [n for n in nodes if isinstance(n, ast.Name | ast.Attribute) and isinstance(n.ctx, ast.Store)]
