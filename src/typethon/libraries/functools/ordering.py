import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.dataclasses.functions import decorated
from typethon.syntax.astutil import source_at
from typethon.syntax.expressions import named
from typethon.syntax.import_forms import unfold_imports
from typethon.syntax.walk import check_items
from typethon.validate.class_shape import members

WRITTEN = {
    "__le__": "return self < other or self == other",
    "__gt__": "return not (self < other) and self != other",
    "__ge__": "return not (self < other)",
}


MODULE = "functools"
NAME = "total_ordering"


def orders(d: ast.expr) -> bool:
    return isinstance(d, ast.Attribute) and d.attr == NAME and named(d.value, (MODULE,))


def complete(node: ast.stmt) -> None:
    if not isinstance(node, ast.ClassDef) or not any(map(orders, node.decorator_list)):
        return
    node.decorator_list = [d for d in node.decorator_list if not orders(d)]
    defined = members(node)
    if "__lt__" not in defined:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "`@total_ordering` completes the comparisons from the `__lt__` of the class",
            help_only(f"define `__lt__` in `{node.name}`"),
        )
    if "__eq__" not in defined and not decorated(node):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "`@total_ordering` uses `==`, which compares by identity in CPython unless the class defines `__eq__`",
            help_only("define `__eq__`, or add `@dataclass`"),
        )
    for name, body in WRITTEN.items():
        if name not in defined:
            node.body += source_at(f'def {name}(self, other: "{node.name}") -> bool:\n    {body}', node)


def lower_total_ordering(tree: ast.Module, errors: Diagnostics) -> None:
    unfold_imports(tree, MODULE, (NAME,), errors)
    check_items(tree, complete, errors)
