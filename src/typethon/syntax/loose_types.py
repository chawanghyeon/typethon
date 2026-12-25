import ast
from collections.abc import Container

from typethon.syntax.annotation_parts import generic_name, present_members, unquoted
from typethon.syntax.walk import walk

CONTAINERS = ("list", "dict", "set", "frozenset", "tuple", "Callable")
LOOSE = "loose"


def bare_containers(annotation: ast.expr, taken: Container[str] = ()) -> list[ast.Name]:
    described = [n.value for n in walk(annotation) if isinstance(n, ast.Subscript)]
    names = [n for n in walk(annotation) if isinstance(n, ast.Name) and n.id in CONTAINERS and n.id not in taken]
    return [n for n in names if n not in described]


def container_of(annotation: ast.expr) -> str | None:
    held = present_members(annotation)
    if len(held) != 1:
        return None
    return held[0].id if isinstance(held[0], ast.Name) else generic_name(held[0])


def loosened(owner: ast.AST, annotation: ast.expr | None, taken: Container[str]) -> ast.expr | None:
    if annotation is None or container_of(annotation) not in CONTAINERS:
        return annotation
    if not bare_containers(unquoted(annotation), taken):
        return annotation
    vars(owner)[LOOSE] = annotation
    return None


def loose_annotation(owner: ast.AST) -> ast.expr | None:
    found = vars(owner).get(LOOSE)
    return found if isinstance(found, ast.expr) else None
