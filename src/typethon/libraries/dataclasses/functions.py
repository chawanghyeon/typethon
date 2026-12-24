import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at
from typethon.libraries.dataclasses.asdict import HIDDEN, from_dataclasses
from typethon.syntax.annotation_parts import union_parts
from typethon.syntax.astutil import anchor_of, source_at, tree_text
from typethon.syntax.calls import visit_arguments
from typethon.syntax.declarations import classes_by_name
from typethon.syntax.expressions import is_none, named
from typethon.syntax.imports import drop_imports
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer

FUNCTIONS = ("replace", "astuple", "fields", "is_dataclass")
SIMPLE = ("int", "float", "str", "bool")
ENUM_BASES = ("Enum", "StrEnum", "IntEnum")
YES, NO = "dataclass__yes", "dataclass__no"
SUPPORT = f"""
class Field__:
    def __init__(self, name: str) -> None:
        self.name: str = name


def {YES}() -> bool:
    return True


def {NO}() -> bool:
    return False
"""


class Renames(Transformer):
    def __init__(self, names: dict[str, str], errors: Diagnostics) -> None:
        self.names = names
        self.errors = errors

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if isinstance(node.func, ast.Name) and node.func.id in self.names:
            node.func.id = HIDDEN + self.names[node.func.id]
            visit_arguments(self, node)
            return node
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id in self.names and isinstance(node.ctx, ast.Load):
            with self.errors.within():
                raise error_at(
                    node, Code.UNSUPPORTED_SYNTAX, f"`{node.id}` is called, as `{node.id}(x)`, not passed on"
                )
        return node


def decorated(node: ast.ClassDef) -> bool:
    return any(named(d.func if isinstance(d, ast.Call) else d, ("dataclass",)) for d in node.decorator_list)


def is_classvar(annotation: ast.expr) -> bool:
    inner = annotation.value if isinstance(annotation, ast.Subscript) else annotation
    return named(inner, ("ClassVar",))


def own_fields(node: ast.ClassDef) -> list[ast.AnnAssign]:
    return [
        i
        for i in node.body
        if isinstance(i, ast.AnnAssign) and isinstance(i.target, ast.Name) and not is_classvar(i.annotation)
    ]


def field_items(node: ast.ClassDef, classes: dict[str, ast.ClassDef]) -> list[ast.AnnAssign] | None:
    own = own_fields(node)
    if not node.bases:
        return own
    base = classes.get(node.bases[0].id) if len(node.bases) == 1 and isinstance(node.bases[0], ast.Name) else None
    inherited = None if base is None else field_items(base, classes)
    if inherited is None:
        return None
    names = {tree_text(i.target) for i in own}
    return [*(i for i in inherited if tree_text(i.target) not in names), *own]


def simple(annotation: ast.expr, enums: set[str]) -> bool:
    if isinstance(annotation, ast.Name):
        return annotation.id in SIMPLE or annotation.id in enums
    sides = union_parts(annotation)
    return sides is not None and is_none(sides[1]) and simple(sides[0], enums)


def class_source(node: ast.ClassDef, items: list[ast.AnnAssign], enums: set[str], wanted: set[str]) -> str:
    names = [tree_text(i.target) for i in items]
    parts: list[str] = []
    if "fields" in wanted:
        made = ", ".join(f"Field__({n!r})" for n in names)
        parts.append(f"def {node.name}__fields() -> list[Field__]:\n    return [{made}]")
    if "astuple" in wanted and items and all(simple(i.annotation, enums) for i in items):
        types = ", ".join(tree_text(i.annotation) for i in items)
        values = ", ".join(f"self.{n}" for n in names)
        parts.append(f"def {node.name}__astuple(self: {node.name}) -> tuple[{types}]:\n    return ({values},)")
    return "\n\n\n".join(parts)


def lower_dataclass_functions(tree: ast.Module, errors: Diagnostics) -> None:
    names = {i.path: i.name for i in drop_imports(tree, lambda i: from_dataclasses(i, FUNCTIONS))}
    if not names:
        return
    Renames(names, errors).visit(tree)
    wanted = set(names.values())
    classes = classes_by_name(tree.body)
    enums = {n.name for n in classes.values() if any(named(b, ENUM_BASES) for b in n.bases)}
    body: list[ast.stmt] = []
    for node in tree.body:
        body.append(node)
        if isinstance(node, ast.ClassDef) and decorated(node):
            items = field_items(node, classes)
            source = "" if items is None else class_source(node, items, enums, wanted)
            body += source_at(source, node) if source else []
    tree.body = body
    if wanted & {"fields", "is_dataclass"}:
        at = after_imports(body)
        errors.shown["Field__"] = "Field"
        tree.body[at:at] = source_at(SUPPORT, anchor_of(body))
