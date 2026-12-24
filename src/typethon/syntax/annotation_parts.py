import ast
from collections.abc import Container
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.syntax.astutil import (
    generic_name,
    is_ellipsis,
    is_none,
    named,
    subscripts,
    tree_text,
    union_parts,
    unquoted,
)
from typethon.syntax.walk import walk

ANNOTATED = "Annotated"


def last_name(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None


def name_of(node: ast.expr) -> str:
    return last_name(node) or ""


def is_annotated(ann: ast.expr | None) -> TypeGuard[ast.Subscript]:
    return isinstance(ann, ast.Subscript) and named(ann.value, (ANNOTATED,))


def ends_annotated(ann: ast.expr | None) -> TypeGuard[ast.Subscript]:
    return isinstance(ann, ast.Subscript) and name_of(ann.value) == ANNOTATED


def annotated_layer(ann: ast.Subscript) -> tuple[ast.expr, list[ast.expr]]:
    parts = subscripts(ann)
    return parts[0], parts[1:]


def annotated_parts(ann: ast.expr) -> tuple[ast.expr, list[ast.expr]]:
    inner: ast.expr = ann
    extra: list[ast.expr] = []
    while is_annotated(inner):
        if len(subscripts(inner)) < 2:
            raise error_at(
                inner,
                Code.INVALID_TYPE_FORM,
                "`Annotated` takes a type and at least one more part, as `Annotated[int, Query(gt=0)]`",
            )
        held, added = annotated_layer(inner)
        inner, extra = held, [*added, *extra]
    return inner, extra


def unannotated(ann: ast.expr | None) -> ast.expr | None:
    while ends_annotated(ann):
        ann = annotated_layer(ann)[0]
    return ann


def carries_metadata(ann: ast.expr) -> bool:
    return any(isinstance(part, ast.expr) and ends_annotated(part) for part in walk(ann))


def plain_type(ann: ast.expr) -> ast.expr:
    shown = unquoted(ann)
    return plain_type(annotated_layer(shown)[0]) if ends_annotated(shown) else ann


def annotation_members(ann: ast.expr | None) -> list[ast.expr]:
    ann = unannotated(ann)
    parts = union_parts(ann) if isinstance(ann, ast.BinOp) else None
    if parts is not None:
        return [member for part in parts for member in annotation_members(part)]
    if isinstance(ann, ast.Subscript) and name_of(ann.value) in ("Optional", "Union"):
        return [member for arg in subscripts(ann) for member in annotation_members(arg)]
    return [] if ann is None else [ann]


def present_members(ann: ast.expr | None) -> list[ast.expr]:
    return [m for m in annotation_members(ann) if not is_none(m)]


def written_members(ann: ast.expr | None) -> tuple[str, ...]:
    return tuple(tree_text(m) for m in present_members(ann))


def immutable(annotation: ast.expr, unchanging: Container[str] = ()) -> bool:
    if isinstance(annotation, ast.Constant):
        return annotation.value is None or annotation.value is Ellipsis
    if isinstance(annotation, ast.Name):
        return annotation.id in ("int", "float", "bool", "str", "bytes") or annotation.id in unchanging
    parts = union_parts(annotation)
    if parts is not None:
        return all(immutable(p, unchanging) for p in parts)
    if isinstance(annotation, ast.Subscript) and generic_name(annotation) in ("Optional", "tuple"):
        return all(immutable(p, unchanging) for p in subscripts(annotation))
    return False


def parameter_type(annotation: ast.expr, unchanging: Container[str] = ()) -> str:
    text = tree_text(annotation)
    return text if immutable(annotation, unchanging) else f"own[{text}]"


def displayed(e: ast.expr) -> str:
    members = annotation_members(e)
    if len(members) > 1:
        return f"Union[{', '.join(map(displayed, members))}]"
    if is_none(e):
        return "NoneType"
    if is_ellipsis(e):
        return "..."
    if isinstance(e, ast.Subscript) and not named(e.value, ("Literal",)):
        return f"{tree_text(e.value)}[{', '.join(map(displayed, subscripts(e)))}]"
    return tree_text(e)


def parametrized(name: str, separator: str = ", ") -> str:
    if "[" not in name:
        return name
    try:
        e = ast.parse(name, mode="eval").body
    except SyntaxError:
        return name
    if not isinstance(e, ast.Subscript):
        return name
    return f"{tree_text(e.value)}[{separator.join(map(displayed, subscripts(e)))}]"
