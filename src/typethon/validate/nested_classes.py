import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.syntax.astutil import placed
from typethon.syntax.declarations import definition_names
from typethon.syntax.names import plain_names
from typethon.syntax.walk import Transformer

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


def hoist_nested_classes(tree: ast.Module, errors: Diagnostics) -> None:
    while True:
        found: Nested = {}
        taken = top_names(tree)
        body: list[ast.stmt] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                nested = [item for item in node.body if isinstance(item, ast.ClassDef)]
                hoisted: list[ast.stmt] = []
                for inner in nested:
                    with errors.within():
                        check_hoistable(node, inner, taken)
                        taken.add(inner.name)
                        hoisted.append(inner)
                if len(hoisted) < len(nested):
                    body.append(node)
                    continue
                found |= {(node.name, inner.name): inner.name for inner in nested}
                body += nested
                node.body = [item for item in node.body if not isinstance(item, ast.ClassDef)]
                node.body = node.body or [placed(ast.Pass(), node)]
            body.append(node)
        if not found:
            return
        tree.body = body
        errors.shown |= {inner: f"{errors.show(outer)}.{inner}" for outer, inner in found}
        Hoisted(found).visit(tree)
