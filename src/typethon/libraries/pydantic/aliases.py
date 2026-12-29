import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.pydantic.types import HOOK_NAMES, acts
from typethon.syntax.annotation_parts import is_annotated, subscripts
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import named
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import walk

Aliases = dict[str, ast.Subscript]


def alias_of(node: ast.stmt) -> tuple[str, ast.Subscript] | None:
    name = assigned_name(node)
    value = node.value if isinstance(node, ast.Assign) else None
    if name is None or not is_annotated(value):
        return None
    return (name, value) if any(called_name(p) in HOOK_NAMES for p in subscripts(value)[1:]) else None


def take_aliases(tree: ast.Module) -> Aliases:
    found: Aliases = {}
    kept: list[ast.stmt] = []
    for node in tree.body:
        alias = alias_of(node)
        if alias is None:
            kept.append(node)
        else:
            found[alias[0]] = alias[1]
    tree.body = kept
    return found


def limit_in(part: ast.AST, limited: set[str]) -> ast.AST | None:
    return next((n for n in walk(part) if acts(n) or named(n, limited)), None)


def refuse_limit(part: ast.AST, limited: set[str], why: str, advice: str) -> None:
    found = limit_in(part, limited)
    if found is not None:
        message = f"`{source_text(found)}` limits a field of a model, and {why}"
        raise error_at(found, Code.UNSUPPORTED_SYNTAX, message, help_only(advice))


def refuse_unread(tree: ast.Module, models: Container[str], errors: Diagnostics) -> None:
    aliases = {name: value for s in tree.body if (name := assigned_name(s)) and (value := getattr(s, "value", None))}
    limited = {name for name, value in aliases.items() if is_annotated(value) and limit_in(value, set())}
    for node in walk(tree):
        if isinstance(node, ast.ClassDef) and node.name not in models:
            for item in (item for item in node.body if isinstance(item, ast.AnnAssign)):
                with errors.within():
                    why, advice = f"`{node.name}` is not one", f"make `{node.name}` a `BaseModel`"
                    refuse_limit(item.annotation, limited, why, advice)
        elif isinstance(node, ast.Subscript) and named(node.value, models):
            with errors.within():
                advice = "write the limit on the field of a model of its own"
                refuse_limit(node.slice, limited, f"`{node.value.id}` takes a plain type here", advice)


def refuse_in(stmt: ast.stmt, aliases: Aliases) -> None:
    for n in walk(stmt):
        if named(n, aliases):
            message = f"`{n.id}` carries validators or a serializer, which typethon runs on a model field alone"
            raise error_at(n, Code.UNSUPPORTED_SYNTAX, message)


def refuse_elsewhere(tree: ast.Module, aliases: Aliases, errors: Diagnostics) -> None:
    for stmt in tree.body:
        with errors.within():
            refuse_in(stmt, aliases)
