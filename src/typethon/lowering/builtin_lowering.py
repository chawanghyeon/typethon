import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.lowering.templates import field_of, joined, piece
from typethon.middle.key_calls import KEY_OPERATORS
from typethon.middle.natives import PREFIX, Native, Natives
from typethon.middle.types import BOOL, FLOAT, INT, STR
from typethon.syntax.arguments import second_of_two
from typethon.syntax.calls import called_on, starred
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.new_nodes import called
from typethon.syntax.walk import Transformer

KEYS = "$keys"
KEY_COMPARISONS = (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)
ASCII_NATIVE = f"{PREFIX}ascii"
FORMAT_NATIVE = f"{PREFIX}format"
IN_RANGE = f"{PREFIX}in_range"
NATIVES: Natives = {
    "ascii": (Native((STR,), STR, "tt_str_ascii"),),
    "in_range": (Native((INT, INT, INT, INT), BOOL, "tt_in_range"),),
    "format": (
        Native((INT, STR), STR, "tt_spec_int"),
        Native((FLOAT, STR), STR, "tt_spec_float"),
        Native((BOOL, STR), STR, "tt_spec_bool"),
        Native((STR, STR), STR, "tt_spec_str"),
    ),
    "field_next": (Native((STR, INT), INT, "tt_field_next"),),
    "field_text": (Native((STR, INT), STR, "tt_field_text"),),
    "field_slot": (Native((STR, INT, INT, INT), INT, "tt_field_slot"),),
    "field_state": (Native((STR, INT, INT), INT, "tt_field_state"),),
    "field_name": (Native((STR, INT), STR, "tt_field_name"),),
    "field_how": (Native((STR, INT), INT, "tt_field_how"),),
    "field_spec": (Native((STR, INT), STR, "tt_field_spec"),),
    "field_nested": (Native((STR, INT, INT), BOOL, "tt_field_nested"),),
    "fields_counted": (Native((STR, INT), INT, "tt_fields_counted"),),
    "field_end": (Native((STR, INT), INT, "tt_field_end"),),
    "percent_next": (Native((STR, INT), INT, "tt_percent_next"),),
    "percent_text": (Native((STR, INT), STR, "tt_percent_text"),),
    "percent_keyed": (Native((STR, INT, STR), BOOL, "tt_percent_keyed"),),
    "percent_key": (Native((STR, INT), STR, "tt_percent_key"),),
    "percent_width": (Native((STR, INT), INT, "tt_percent_width"),),
    "percent_prec": (Native((STR, INT), INT, "tt_percent_prec"),),
    "percent_starred": (Native((STR, INT, BOOL), BOOL, "tt_percent_starred"),),
    "percent_star": (Native((INT,), INT, "tt_percent_star"),),
    "percent_kind": (Native((STR, INT), INT, "tt_percent_kind"),),
    "percent_known": (Native((STR, INT), INT, "tt_percent_known"),),
    "percent_alt": (Native((STR, INT), BOOL, "tt_percent_alt"),),
    "percent_end": (Native((STR, INT), INT, "tt_percent_end"),),
    "percent_int": (Native((INT, INT, INT, BOOL), STR, "tt_percent_int"),),
    "percent_real": (Native((FLOAT, INT, INT, BOOL), STR, "tt_percent_real"),),
    "percent_char": (Native((STR, INT), STR, "tt_percent_char"),),
    "percent_other": (Native((STR, INT), STR, "tt_percent_other"),),
    "percent_laid": (Native((STR, STR, INT, INT, INT), STR, "tt_percent_laid"),),
}
FORMATTED = tuple(native.params[0] for native in NATIVES["format"])


def key_view(e: ast.expr) -> ast.expr | None:
    return called_on(e, "keys") if isinstance(e, ast.Call) and not e.args and not e.keywords else None


def set_like(e: ast.expr) -> bool:
    return isinstance(e, ast.Set | ast.SetComp) or (isinstance(e, ast.Call) and named(e.func, ("set", "frozenset")))


def key_set(e: ast.expr, name: str) -> ast.expr:
    base = key_view(e)
    return e if base is None else called(name, [base], e)


class BuiltinRewriter(Transformer):
    def __init__(self, defined: Container[str]) -> None:
        self.defined = defined

    def own(self, node: ast.Call, name: str) -> bool:
        return named(node.func, (name,)) and name not in self.defined

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if self.own(node, "format"):
            return self.formatted(node)
        if self.own(node, "ascii"):
            return self.ascii_of(node)
        if self.own(node, "min") or self.own(node, "max"):
            return self.in_pairs(node)
        return node

    def in_pairs(self, node: ast.Call) -> ast.expr:
        if len(node.args) < 3 or node.keywords or starred(node.args):
            return node
        assert isinstance(node.func, ast.Name)
        first, *others = node.args
        for other in others:
            first = called(node.func.id, [first, other], node)
        return first

    def formatted(self, node: ast.Call) -> ast.expr:
        if not 1 <= len(node.args) <= 2 or node.keywords or starred(node.args):
            raise error_at(node, Code.INVALID_ARGUMENTS, "`format` takes a value and a format spec")
        spec = second_of_two(node)
        text = "" if spec is None else string_literal(spec)
        if text is not None:
            spec = joined([piece(text, node)], node) if text else None
        return joined([field_of(node.args[0], -1, spec, node)], node)

    def ascii_of(self, node: ast.Call) -> ast.expr:
        if len(node.args) != 1 or node.keywords:
            raise error_at(node, Code.INVALID_ARGUMENTS, "`ascii` takes one value")
        return called(ASCII_NATIVE, [called("repr", node.args, node)], node)

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        self.generic_visit(node)
        views = (key_view(node.left) is not None, key_view(node.right) is not None)
        if type(node.op) in KEY_OPERATORS and self.viewed(node.left, node.right, views):
            node.left, node.right = key_set(node.left, KEYS), key_set(node.right, KEYS)
        return node

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        self.generic_visit(node)
        if len(node.ops) != 1 or not isinstance(node.ops[0], KEY_COMPARISONS):
            return node
        views = (key_view(node.left) is not None, key_view(node.comparators[0]) is not None)
        if self.viewed(node.left, node.comparators[0], views):
            node.left, node.comparators[0] = key_set(node.left, "set"), key_set(node.comparators[0], "set")
        return node

    def viewed(self, left: ast.expr, right: ast.expr, views: tuple[bool, bool]) -> bool:
        if all(views):
            return True
        return (views[0] and set_like(right)) or (views[1] and set_like(left))
