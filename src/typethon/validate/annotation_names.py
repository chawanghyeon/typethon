import ast
from collections.abc import Mapping
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    error_at,
    import_fix,
    inside_library,
)
from typethon.syntax.annotation_parts import QUOTED
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import named
from typethon.syntax.walk import walk
from typethon.validate.class_shape import is_async_context_manager, is_context_manager, type_annotations
from typethon.validate.dataclass_shape import is_field_call
from typethon.validate.imports import IMPORTED_NAMES
from typethon.validate.module import Module

FUTURE_HELP = "add `from __future__ import annotations`, so CPython does not evaluate annotations"


def future_fix() -> Fix:
    return Fix(FUTURE_HELP, Applicability.SAFE, (), (("__future__", "annotations"),))


def annotations(tree: ast.AST) -> list[ast.expr]:
    found = type_annotations(tree)
    for node in walk(tree):
        if isinstance(node, ast.AnnAssign) and is_field_call(node.value):
            found.append(node.value)
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            found += node.decorator_list
        if isinstance(node, ast.ClassDef):
            found += node.bases
    return found


def missing_import(node: ast.AST, module: str, name: str) -> CompileError:
    return error_at(node, Code.MISSING_IMPORT, f"`{name}` is used without an import", import_fix(module, name))


def written_in(stmt: ast.stmt, part: ast.expr) -> bool:
    decorators = [d.lineno for d in getattr(stmt, "decorator_list", [])]
    first, last = min([stmt.lineno, *decorators]), stmt.end_lineno or stmt.lineno
    return first <= part.lineno <= last and getattr(stmt, "file", None) == getattr(part, "file", None)


def validate_imported_names(stmt: ast.stmt, names: set[str], module: Module) -> None:
    read = [n for n in walk(stmt) if isinstance(n, ast.Name) and n.id in module.libraries.homes]
    given = {n.id for n in read if isinstance(n.ctx, ast.Store)}
    used = [n for n in read if n.id not in given]
    apart = [*module.aliases.values(), *module.new_types.values(), *module.markers.erased]
    spelled = [*annotations(stmt), *(part for part in apart if written_in(stmt, part)), *used]
    check_imported_names(spelled, names, module.libraries.homes)


def check_imported_names(spelled: list[ast.expr], names: set[str], given: Mapping[str, str]) -> None:
    homes = {**IMPORTED_NAMES, **given}
    for part in (n for e in spelled for n in walk(e)):
        missing = isinstance(part, ast.Name) and part.id in homes and part.id not in names
        written = missing and isinstance(part, ast.Name) and source_text(part) == part.id
        if written and not inside_library(part):
            raise missing_import(part, homes[part.id], part.id)


def check_context_imports(funcs: list[ast.FunctionDef], names: set[str]) -> None:
    for func in funcs:
        for check, word in ((is_context_manager, "contextmanager"), (is_async_context_manager, "asynccontextmanager")):
            if check(func) and word not in names:
                raise missing_import(func.decorator_list[0], "contextlib", word)


def is_callable(annotation: ast.expr | None) -> TypeGuard[ast.Subscript]:
    return isinstance(annotation, ast.Subscript) and named(annotation.value, ("Callable",))


def eager_annotations(node: ast.stmt) -> list[ast.expr]:
    if isinstance(node, ast.ClassDef):
        return [e for item in node.body for e in eager_annotations(item)]
    if isinstance(node, ast.FunctionDef):
        return [e for e in annotations(node.args) if e is not None] + ([node.returns] if node.returns else [])
    return [node.annotation] if isinstance(node, ast.AnnAssign) else []


def validate_annotation_order(tree: ast.Module, errors: Diagnostics, file: int | None = None) -> None:
    later = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    for node in tree.body:
        parts = [] if node.lineno < 1 else [n for e in eager_annotations(node) for n in walk(e)]
        quoted = {id(n) for part in parts if QUOTED in vars(part) for n in walk(part)}
        for part in [part for part in parts if named(part, later) and id(part) not in quoted][:1]:
            message = f"`{part.id}` is not defined yet where CPython evaluates this annotation"
            errors.record(error_at(part, Code.FORWARD_REFERENCE, message, future_fix()), file=file)
        if isinstance(node, ast.ClassDef):
            later.discard(node.name)
