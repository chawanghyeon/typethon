import ast
import builtins
from collections.abc import Iterable, Iterator, Mapping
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
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import source_text
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import is_none, named
from typethon.syntax.imports import imported_by
from typethon.syntax.scopes import scope_table
from typethon.syntax.statements import assigned_value
from typethon.syntax.walk import children, own_nodes, walk
from typethon.validate.class_shape import is_async_context_manager, is_context_manager, type_annotations
from typethon.validate.dataclass_shape import is_field_call
from typethon.validate.imports import IMPORTED_NAMES
from typethon.validate.module import Module

ON_DEMAND = 314
HELD_VALUES = (ast.Constant, ast.UnaryOp, ast.JoinedStr, ast.List, ast.Dict, ast.Set, ast.Tuple, ast.Lambda)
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
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return annotations(node.args) + ([node.returns] if node.returns else [])
    return [node.annotation] if isinstance(node, ast.AnnAssign) else []


def evaluated(e: ast.AST) -> list[ast.AST]:
    return [] if isinstance(e, ast.Lambda) else [e, *(n for part in children(e) for n in evaluated(part))]


def operands(e: ast.AST) -> list[ast.expr]:
    if isinstance(e, ast.BinOp):
        return [e.left, e.right]
    return [e.value] if isinstance(e, ast.Subscript | ast.Attribute) else []


def names_given(stmt: ast.stmt) -> set[str]:
    if isinstance(stmt, ast.AnnAssign) and stmt.value is None:
        return set()
    if defines(stmt):
        return {stmt.name}
    imported = {i.local for n in [stmt, *own_nodes(stmt)] for i in imported_by(n)}
    return imported | scope_table(ast.Module([stmt], [])).sites.keys()


def names_coming(body: Iterable[ast.stmt]) -> set[str]:
    return set[str]().union(*map(names_given, body)) - vars(builtins).keys()


class Loading:
    def __init__(self) -> None:
        self.given: dict[str, ast.stmt] = {}

    def misread(self, stmt: ast.stmt, own: dict[str, ast.stmt], coming: set[str]) -> Iterator[CompileError]:
        if isinstance(stmt, ast.ClassDef):
            inside, held = dict[str, ast.stmt](), coming | names_coming(stmt.body)
            for item in stmt.body:
                yield from self.misread(item, inside, held)
        for annotation in eager_annotations(stmt):
            yield from self.unready(annotation, own, coming)
        own |= dict.fromkeys(names_given(stmt), stmt)

    def unready(self, annotation: ast.expr, own: dict[str, ast.stmt], coming: set[str]) -> Iterator[CompileError]:
        nodes = evaluated(annotation)
        used = [part for n in nodes for part in operands(n)]
        for part in (n for n in nodes if isinstance(n, ast.Name)):
            given = own.get(part.id) or self.given.get(part.id)
            if given is None and part.id in coming:
                yield misread_name(part, "is not defined yet")
            elif isinstance(given, ast.FunctionDef | ast.AsyncFunctionDef) and part in used:
                yield misread_name(part, f"is the function of line {given.lineno}")


def misread_name(part: ast.Name, state: str) -> CompileError:
    message = f"`{part.id}` {state} where CPython evaluates this annotation"
    return error_at(part, Code.FORWARD_REFERENCE, message, future_fix())


def validate_annotation_order(text: str, errors: Diagnostics, file: int | None = None) -> None:
    tree, loading = ast.parse(text), Loading()
    coming = names_coming(tree.body)
    for stmt in tree.body:
        for found in [*loading.misread(stmt, loading.given, coming)][:1]:
            errors.record(found, file=file)


def field_value(stmt: ast.stmt) -> ast.expr | None:
    value = assigned_value(stmt)
    made = isinstance(stmt, ast.AnnAssign) and isinstance(value, ast.Call)
    return value if made or isinstance(value, HELD_VALUES) else None


def refused_names(e: ast.AST, held: Mapping[str, ast.expr]) -> list[ast.Name]:
    parts = operands(e)
    names = [part for part in parts if named(part, held)]
    given = [held[part.id] if named(part, held) else part for part in parts]
    if not isinstance(e, ast.BinOp) or all(map(is_none, given)):
        return names
    return [name for name in names if not is_none(held[name.id])]


def field_reads(cls: ast.ClassDef) -> Iterator[tuple[ast.Name, CompileError | None]]:
    held: dict[str, ast.expr] = {}
    for item in cls.body:
        names, value = names_given(item), field_value(item)
        after = {name: kept for name, kept in held.items() if name not in names}
        after |= dict.fromkeys(names, value) if value is not None and len(names) == 1 else {}
        held = after if isinstance(item, ast.AnnAssign) else held
        for annotation in eager_annotations(item):
            nodes = evaluated(annotation)
            refused = {id(name) for e in nodes for name in refused_names(e, held)}
            for part in (n for n in nodes if named(n, held)):
                state = f"holds the value of line {held[part.id].lineno}"
                yield part, misread_name(part, state) if id(part) in refused else None
        held = after


def classes_in(body: list[ast.stmt]) -> list[ast.ClassDef]:
    own = [node for node in body if isinstance(node, ast.ClassDef)]
    return [*own, *(inner for node in own for inner in classes_in(node.body))]


def postpones(tree: ast.Module) -> bool:
    futures = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "__future__"]
    return any(alias.name == "annotations" for n in futures for alias in n.names)


def validate_field_reads(tree: ast.Module, errors: Diagnostics) -> None:
    joined = any(getattr(node, "file", None) is not None for node in tree.body)
    answered = {(d.span.line, d.span.col, d.span.file) for d in errors.found}
    for key, top in list(errors.tops.items()) if PYTHON < ON_DEMAND else []:
        written, file = ast.parse(top.text), key if joined else None
        for cls in [] if postpones(written) else classes_in(written.body):
            reads = [*field_reads(cls)]
            wrong = [error for _, error in reads if error is not None]
            if wrong and answered.isdisjoint((name.lineno, name.col_offset, file) for name, _ in reads):
                errors.record(wrong[0], file=file)
