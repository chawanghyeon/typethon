import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.dataclasses.functions import decorated
from typethon.syntax.annotation_parts import named_base, unquoted
from typethon.syntax.astutil import source_at, tree_text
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


def ordered(d: ast.expr) -> bool:
    given = d.keywords if isinstance(d, ast.Call) else []
    return any(kw.arg == "order" and isinstance(kw.value, ast.Constant) and kw.value.value is True for kw in given)


def compared(node: ast.ClassDef) -> set[str]:
    made = {"__eq__"} if decorated(node) else set[str]()
    return made | set(members(node)) | ({"__lt__", *WRITTEN} if any(map(ordered, node.decorator_list)) else set())


def complete_class(node: ast.stmt, known: dict[str, set[str]]) -> None:
    if isinstance(node, ast.ClassDef):
        above = set[str]().union(*(known.get(named_base(base) or "", set()) for base in node.bases))
        complete(node, above)
        known[node.name] = above | compared(node)


def complete(node: ast.ClassDef, above: set[str]) -> None:
    if not any(map(orders, node.decorator_list)):
        return
    node.decorator_list = [d for d in node.decorator_list if not orders(d)]
    own = members(node)
    defined = above | set(own)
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
    given = own["__lt__"].args.args[1:] if "__lt__" in own else []
    other = unquoted(given[0].annotation) if given and given[0].annotation is not None else None
    kind = repr(tree_text(other) if isinstance(other, ast.Subscript) else node.name)
    for name, body in WRITTEN.items():
        if name not in defined:
            node.body += source_at(f"def {name}(self, other: {kind}) -> bool:\n    {body}", node)


def lower_total_ordering(tree: ast.Module, errors: Diagnostics) -> None:
    unfold_imports(tree, MODULE, (NAME,), errors)
    known: dict[str, set[str]] = {}
    check_items(tree, lambda node: complete_class(node, known), errors)
