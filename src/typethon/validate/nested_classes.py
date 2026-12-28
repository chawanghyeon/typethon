import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only, span_of
from typethon.diagnostics.private_names import as_spelled
from typethon.middle.special import QUALIFIED, stands_in
from typethon.syntax.astutil import placed
from typethon.syntax.declarations import (
    classes_by_name,
    decorated_by,
    defines,
    definition_names,
    functions_by_name,
)
from typethon.syntax.expressions import named
from typethon.syntax.names import plain_names
from typethon.syntax.scopes import Shadowing
from typethon.syntax.statements import assigned_names
from typethon.syntax.walk import Transformer, walk
from typethon.validate.class_shape import based_on, is_enum, is_record

Nested = dict[tuple[str, str], str]


def top_names(tree: ast.Module) -> set[str]:
    assigned = (t for n in tree.body if isinstance(n, ast.Assign) for t in n.targets)
    return definition_names(tree.body) | set(plain_names(assigned))


def check_hoistable(outer: ast.ClassDef, inner: ast.ClassDef, taken: set[str]) -> None:
    if inner.decorator_list:
        raise error_at(
            inner,
            Code.INVALID_CLASS_DEFINITION,
            f"`{inner.name}` is nested in `{outer.name}`, where CPython prints a dataclass as "
            f"`{outer.name}.{inner.name}(...)`",
            help_only(f"define `{inner.name}` at the top level"),
        )
    if inner.name in taken:
        raise error_at(
            inner,
            Code.NAME_CONFLICT,
            f"`{inner.name}` is nested in `{outer.name}`, and typethon gives a nested class its own module-level "
            f"name, which `{inner.name}` already has",
            help_only(f"rename the nested `{inner.name}`"),
        )


class Hoisted(Transformer):
    def __init__(self, found: Nested) -> None:
        self.found = found

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.value, ast.Name) and (node.value.id, node.attr) in self.found:
            return placed(ast.Name(node.attr, node.ctx), node)
        return node


class ReceiverReads(Shadowing):
    def __init__(self, receiver: str, inner: set[str]) -> None:
        super().__init__()
        self.receiver = receiver
        self.inner = inner

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if node.attr not in self.inner or self.visible(node.value, (self.receiver,)) is None:
            return node
        return placed(ast.Name(node.attr, node.ctx), node)


def fixed_names(tree: ast.Module, found: Nested) -> Nested:
    given = {n.attr for n in walk(tree) if isinstance(n, ast.Attribute) and not isinstance(n.ctx, ast.Load)}
    for cls in classes_by_name(tree.body).values():
        for item in cls.body:
            given |= {item.name} if defines(item) else set()
            given |= set(assigned_names(item)) if isinstance(item, ast.Assign | ast.AnnAssign) else set()
    return {pair: name for pair, name in found.items() if name not in given}


def nested_in(cls: ast.ClassDef, classes: dict[str, ast.ClassDef], found: Nested) -> set[str]:
    bases = [classes[b.id] for b in cls.bases if named(b, classes) and b.id != cls.name]
    return {inner for outer, inner in found if outer == cls.name}.union(
        *(nested_in(base, {n: c for n, c in classes.items() if n != cls.name}, found) for base in bases)
    )


def read_through_objects(tree: ast.Module, found: Nested) -> None:
    fixed, classes = fixed_names(tree, found), classes_by_name(tree.body)
    for cls in classes.values():
        inner = nested_in(cls, classes, fixed)
        for method in functions_by_name(cls.body).values() if inner else ():
            if method.args.args and not decorated_by(method, "staticmethod"):
                reads = ReceiverReads(method.args.args[0].arg, inner)
                method.body = [reads.visit(s) for s in method.body]


def holds_lifted(node: ast.stmt) -> bool:
    if not isinstance(node, ast.ClassDef):
        return False
    return is_enum(node) or is_record(node) or based_on(node, "Flag") or any(map(holds_lifted, node.body))


def is_class(node: ast.stmt) -> bool:
    return isinstance(node, ast.ClassDef)


def hoist_nested_classes(tree: ast.Module, errors: Diagnostics, chosen: Callable[[ast.stmt], bool] = is_class) -> None:
    while True:
        found: Nested = {}
        taken = top_names(tree)
        body: list[ast.stmt] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                nested = [item for item in node.body if isinstance(item, ast.ClassDef) and chosen(item)]
                hoisted: list[ast.stmt] = []
                for inner in nested:
                    with errors.within():
                        check_hoistable(node, inner, taken)
                        taken.add(inner.name)
                        hoisted.append(inner)
                if len(hoisted) < len(nested):
                    errors.covered |= set(map(span_of, nested))
                    body.append(node)
                    continue
                found |= {(node.name, inner.name): inner.name for inner in nested}
                body += nested
                node.body = [item for item in node.body if item not in nested]
                node.body = node.body or [placed(ast.Pass(), node)]
            body.append(node)
        if not found:
            return
        tree.body = body
        made = classes_by_name(body)
        errors.shown |= {inner: f"{errors.show(outer)}.{as_spelled(inner, outer)}" for outer, inner in found}
        for outer, inner in found:
            above = vars(made[outer]).get(QUALIFIED, errors.show(outer))
            stands_in(made[inner], f"{above}.{as_spelled(inner, outer)}")
        Hoisted(found).visit(tree)
        read_through_objects(tree, found)
