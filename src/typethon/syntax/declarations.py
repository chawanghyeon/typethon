import ast
from collections.abc import Container, Iterable
from typing import TypeGuard

from typethon.syntax.astutil import tree_text
from typethon.syntax.expressions import named
from typethon.syntax.walk import walk


def field_name(field: ast.AnnAssign) -> str:
    return tree_text(field.target)


def classes_by_name(nodes: Iterable[ast.AST]) -> dict[str, ast.ClassDef]:
    return {n.name: n for n in nodes if isinstance(n, ast.ClassDef)}


def functions_by_name(body: Iterable[ast.AST]) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    return {s.name: s for s in body if isinstance(s, ast.FunctionDef | ast.AsyncFunctionDef)}


def defines(node: ast.AST) -> TypeGuard[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)


def functions_in(node: ast.AST) -> list[ast.FunctionDef]:
    return [n for n in walk(node) if isinstance(n, ast.FunctionDef)]


def definition_names(nodes: Iterable[ast.AST]) -> set[str]:
    return {n.name for n in nodes if isinstance(n, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)}


def annotated_fields(node: ast.ClassDef) -> list[ast.AnnAssign]:
    return [i for i in node.body if isinstance(i, ast.AnnAssign) and isinstance(i.target, ast.Name)]


def classes_in(nodes: Iterable[ast.AST], names: Container[str]) -> list[ast.ClassDef]:
    return [n for n in nodes if is_class_in(n, names)]


def is_class_in(node: ast.AST, names: Container[str]) -> TypeGuard[ast.ClassDef]:
    return isinstance(node, ast.ClassDef) and node.name in names


def decorated_by(item: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> bool:
    return any(named(d, (name,)) for d in item.decorator_list)
