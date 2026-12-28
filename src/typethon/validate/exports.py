import ast
from collections.abc import Container
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Edit,
    Fix,
    error_at,
    help_only,
    replaced,
    span_of,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import listed_items, string_literal
from typethon.syntax.imports import imported_by
from typethon.syntax.names import is_store
from typethon.syntax.walk import walk
from typethon.validate.class_shape import constant

LISTED = "__all__"


def declares_exports(node: ast.stmt) -> bool:
    named = constant(node)
    return named is not None and named[0] == LISTED


def export_names(node: ast.stmt, value: ast.expr, earlier: list[str] | None) -> list[str]:
    if earlier is not None:
        raise error_at(
            node, Code.INVALID_TOP_LEVEL, "`__all__` is already set", help_only("list every exported name once")
        )
    items = listed_items(value)
    names = [name for e in items if (name := string_literal(e)) is not None]
    if len(names) != len(items):
        raise error_at(node, Code.INVALID_TOP_LEVEL, "`__all__` is a list of names as string literals")
    return names


def bound_by(stmt: ast.stmt) -> list[str]:
    if isinstance(stmt, ast.Import | ast.ImportFrom):
        return [i.local for i in imported_by(stmt)]
    return [stmt.name] if defines(stmt) else [n.id for n in walk(stmt) if is_store(n)]


def without_item(items: list[ast.expr], at: int) -> Edit:
    whole = span_of(items[at])
    if at + 1 < len(items):
        after = span_of(items[at + 1])
        whole = replace(whole, end_line=after.line, end_col=after.col)
    elif at > 0:
        before = span_of(items[at - 1])
        whole = replace(whole, line=before.end_line, col=before.end_col)
    return Edit(whole, "")


def without_items(value: ast.expr, at: int, gone: Container[str | None]) -> Edit:
    items = listed_items(value)
    kept = [source_text(e) for e in items if string_literal(e) not in gone]
    if isinstance(value, ast.Tuple) and len(kept) == 1:
        return replaced(value, f"({kept[0]},)")
    return without_item(items, at) if kept else replaced(value, "[]" if isinstance(value, ast.List) else "()")


def unlisted(node: ast.stmt, name: str, message: str, gone: Container[str | None]) -> CompileError:
    found = constant(node)
    items = [] if found is None else listed_items(found[1].value)
    at = next((k for k, e in enumerate(items) if string_literal(e) == name), None)
    if found is None or at is None:
        return error_at(node, Code.INVALID_TOP_LEVEL, message)
    edit = without_items(found[1].value, at, gone)
    return error_at(
        items[at],
        Code.INVALID_TOP_LEVEL,
        message,
        Fix(f'take "{name}" out of `__all__`', Applicability.UNSAFE, (edit,)),
    )


def names_in(node: ast.stmt) -> list[str]:
    found = constant(node)
    listed = [] if found is None else map(string_literal, listed_items(found[1].value))
    return [name for name in listed if name is not None]


def undefined_exports(tree: ast.Module, taken: Container[str] = ()) -> list[CompileError]:
    bound, problems = {name for stmt in tree.body for name in bound_by(stmt)}, []
    for node in [n for n in tree.body if declares_exports(n)]:
        missing = [name for name in names_in(node) if name not in bound and name not in taken]
        for name in missing:
            message = f"`{name}` in `__all__` is not defined at the top level of the module"
            problems.append(unlisted(node, name, message, missing))
    return problems


def validate_exports(tree: ast.Module, names: list[str], defined: Container[str]) -> None:
    declared = {name: n for n in tree.body if declares_exports(n) for name in names_in(n)}
    for name in names:
        if name not in defined and name in declared:
            raise unlisted(
                declared[name],
                name,
                f"`{name}` in `__all__` is not a top-level function, class, exception or constant, "
                "which are what Python can take from a compiled module",
                (name,),
            )
