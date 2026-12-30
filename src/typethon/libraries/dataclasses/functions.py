import ast
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Diagnostics, Fix, error_at, help_only, replaced
from typethon.libraries.dataclasses.asdict import HIDDEN, from_dataclasses
from typethon.libraries.dataclasses.tuples import Tuples, listed
from typethon.middle.library import Expansion, Libraries
from typethon.syntax.astutil import anchor_of, placed, source_at, source_text, tree_text, write_as
from typethon.syntax.calls import visit_arguments
from typethon.syntax.declarations import annotated_fields, classes_by_name
from typethon.syntax.expressions import named
from typethon.syntax.imports import drop_imports
from typethon.syntax.new_nodes import constants_at
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, parents_in, walk

FUNCTIONS = ("replace", "astuple", "fields", "is_dataclass")
ENUM_BASES = ("Enum", "StrEnum", "IntEnum")
FIELD_TABLE = "__dataclass_fields__"
READERS = ("list", "tuple", "set", "frozenset", "sorted", "len", "enumerate", "zip", "iter")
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


def base_class(node: ast.ClassDef, classes: dict[str, ast.ClassDef]) -> ast.ClassDef | None:
    only = node.bases[0] if len(node.bases) == 1 else None
    return classes.get(only.id) if isinstance(only, ast.Name) else None


def is_record(node: ast.ClassDef, classes: dict[str, ast.ClassDef]) -> bool:
    seen: list[ast.ClassDef] = []
    above: ast.ClassDef | None = node
    while above is not None and above not in seen and not decorated(above):
        seen.append(above)
        above = base_class(above, classes)
    return above is not None and decorated(above)


def field_items(node: ast.ClassDef, classes: dict[str, ast.ClassDef]) -> list[ast.AnnAssign] | None:
    named = named_items(node, classes)
    return None if named is None else [i for i in named if not is_classvar(i.annotation)]


def named_items(node: ast.ClassDef, classes: dict[str, ast.ClassDef]) -> list[ast.AnnAssign] | None:
    own = annotated_fields(node) if decorated(node) else []
    if not node.bases:
        return own
    base = base_class(node, classes)
    inherited = None if base is None else named_items(base, classes)
    if inherited is None:
        return None
    return list({tree_text(i.target): i for i in [*inherited, *own]}.values())


def class_source(node: ast.ClassDef, items: list[ast.AnnAssign], tuples: Tuples | None, wanted: set[str]) -> str:
    names = [tree_text(i.target) for i in items]
    parts: list[str] = []
    if "fields" in wanted:
        made = ", ".join(f"Field__({n!r})" for n in names)
        parts.append(f"def ${node.name}__fields() -> list[Field__]:\n    return [{made}]")
    held = None if tuples is None else tuples.of_class(node.name)
    if held is not None:
        types, values = listed(held)
        parts.append(f"def ${node.name}__astuple(self: {node.name}) -> tuple[{types}]:\n    return ({values},)")
    return "\n\n\n".join(parts)


def is_field_table(node: ast.AST) -> TypeGuard[ast.Attribute]:
    return isinstance(node, ast.Attribute) and node.attr == FIELD_TABLE and isinstance(node.value, ast.Name)


def reads_names(parent: ast.AST, node: ast.expr) -> bool:
    if isinstance(parent, ast.Call):
        return named(parent.func, READERS) and node in parent.args
    if isinstance(parent, ast.Compare):
        return node in parent.comparators and all(isinstance(op, ast.In | ast.NotIn) for op in parent.ops)
    return isinstance(parent, ast.For | ast.comprehension | ast.Starred)


class FieldTables(Transformer):
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        self.parents = parents_in(tree)
        self.classes = classes_by_name(tree.body)
        self.errors = errors

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if not is_field_table(node):
            return node
        owner = self.classes.get(node.value.id) if isinstance(node.value, ast.Name) else None
        items = named_items(owner, self.classes) if owner is not None and is_record(owner, self.classes) else None
        if items and reads_names(self.parents[node], node):
            names = placed(ast.List(constants_at([tree_text(i.target) for i in items], node), ast.Load()), node)
            write_as(names, node)
            return names
        with self.errors.within():
            advice = self.listed(node) or help_only("loop over `fields(C)` with `from dataclasses import fields`")
            message = f"`{FIELD_TABLE}` is read only for the names of a dataclass, as `list(C.{FIELD_TABLE})`"
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, advice)
        return node

    def listed(self, node: ast.Attribute) -> Fix | None:
        method = self.parents[node]
        call = self.parents.get(method)
        if not isinstance(method, ast.Attribute) or method.attr != "values" or not isinstance(call, ast.Call):
            return None
        text = f"fields({source_text(node.value)})"
        needs = (("dataclasses", "fields"),)
        return Fix(f"write `{text}`", Applicability.UNSAFE, (replaced(call, text),), needs)


def tuples_of(tree: ast.Module, classes: dict[str, ast.ClassDef], libraries: Libraries) -> Tuples:
    enums = {n.name for n in classes.values() if any(named(b, ENUM_BASES) for b in n.bases)}
    handles = {name for name, rules in libraries.class_rules.items() if rules.handle}
    extended = {tree_text(base) for n in classes.values() for base in n.bases}

    def items_of(name: str) -> list[ast.AnnAssign] | None:
        node = classes.get(name)
        return field_items(node, classes) if node is not None and is_record(node, classes) else None

    return Tuples({*enums, *handles, *libraries.origins, *libraries.distinct}, extended, items_of)


def lower_dataclass_functions(tree: ast.Module, given: Expansion) -> None:
    errors = given.errors
    if any(is_field_table(n) for n in walk(tree)):
        FieldTables(tree, errors).visit(tree)
    names = {i.path: i.name for i in drop_imports(tree, lambda i: from_dataclasses(i, FUNCTIONS))}
    if not names:
        return
    Renames(names, errors).visit(tree)
    wanted = set(names.values())
    classes = classes_by_name(tree.body)
    tuples = tuples_of(tree, classes, given.libraries) if "astuple" in wanted else None
    body: list[ast.stmt] = []
    for node in tree.body:
        body.append(node)
        if isinstance(node, ast.ClassDef) and is_record(node, classes):
            items = field_items(node, classes)
            source = "" if items is None else class_source(node, items, tuples, wanted)
            body += source_at(source, node) if source else []
    tree.body = body
    if wanted & {"fields", "is_dataclass"}:
        at = after_imports(body)
        errors.shown["Field__"] = "Field"
        tree.body[at:at] = source_at(SUPPORT, anchor_of(body))
