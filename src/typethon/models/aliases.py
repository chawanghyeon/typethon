import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.models.fields import HOOK_NAMES
from typethon.syntax.astutil import assigned_name, called_name, generic_name, named, subscripts
from typethon.syntax.walk import copied, walk

Aliases = dict[str, ast.Subscript]


def alias_of(node: ast.stmt) -> tuple[str, ast.Subscript] | None:
    name = assigned_name(node)
    value = node.value if isinstance(node, ast.Assign) else None
    if name is None or not isinstance(value, ast.Subscript) or generic_name(value) != "Annotated":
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


def swapped(annotation: ast.expr, aliases: Aliases) -> ast.expr:
    if named(annotation, aliases):
        return copied(aliases[annotation.id])
    wraps = isinstance(annotation, ast.Subscript) and generic_name(annotation) == "Annotated"
    parts = annotation.slice if wraps else None
    if isinstance(parts, ast.Tuple) and parts.elts:
        parts.elts[0] = swapped(parts.elts[0], aliases)
    return annotation


def substitute_aliases(node: ast.ClassDef, aliases: Aliases) -> None:
    for item in node.body:
        if isinstance(item, ast.AnnAssign):
            item.annotation = swapped(item.annotation, aliases)


def refuse_elsewhere(tree: ast.Module, aliases: Aliases) -> None:
    for n in walk(tree):
        if named(n, aliases):
            message = (
                f"`{n.id}` carries validators or a serializer, which run on a model field whose whole annotation "
                f"is `{n.id}`, and nowhere else in typethon"
            )
            raise error_at(n, Code.UNSUPPORTED_SYNTAX, message)
