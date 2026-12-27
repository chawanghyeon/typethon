import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.expand.enum_lower import Info, Lifts, Statics, lift, method_kind
from typethon.middle.program import ClassTools
from typethon.syntax.names import is_dunder
from typethon.validate.class_shape import field_name, is_field, is_record


def lower_record(node: ast.ClassDef, errors: Diagnostics) -> Lifts:
    lifts = Lifts([], {}, {}, {})
    methods = [item for item in node.body if isinstance(item, ast.FunctionDef)]
    taken = {field_name(item) for item in node.body if is_field(item)}
    for item in methods:
        if is_dunder(item.name) and item.name != "__str__":
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                f"a NamedTuple is a tuple, and `{item.name}` would change how it acts as one",
                help_only("use a `@dataclass` class for a value with this method"),
            )
        if item.name in taken:
            raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has a field or method `{item.name}`")
        taken.add(item.name)
        lift(node, item, method_kind(item, "a NamedTuple"), lifts, errors)
    node.body = [item for item in node.body if item not in methods] or node.body
    vars(node)["class_tools"] = ClassTools(lifts.methods, lifts.properties, {}, lifts.statics, lifts.text)
    return lifts


def lower_records(tree: ast.Module, errors: Diagnostics) -> None:
    known, lowered = len(errors.found), dict[str, Lifts]()
    for node in tree.body:
        with errors.within():
            if isinstance(node, ast.ClassDef) and is_record(node):
                lowered[node.name] = lower_record(node, errors)
    errors.settle_after(known, tree)
    lowered = {name: made for name, made in lowered.items() if made.functions}
    if not lowered:
        return
    statics = Statics({name: Info(name, 0, {}, made.statics) for name, made in lowered.items()})
    body: list[ast.stmt] = []
    for node in tree.body:
        body.append(statics.visit(node))
        if isinstance(node, ast.ClassDef) and node.name in lowered:
            body += map(statics.visit, lowered[node.name].functions)
    tree.body = body
