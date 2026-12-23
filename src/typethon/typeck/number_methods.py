import ast
import sys
from collections.abc import Container, Iterable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.natives import Native
from typethon.middle.program import CallTarget, Extern, Intrinsic, Rewrite
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, STR, Mode, TupleT, Type, show
from typethon.syntax.astutil import called_method, placed, string_literal, write_as
from typethon.typeck.context import CheckContext

BYTE_ORDERS = {"little": 1, "big": 0}
BYTES_ARGUMENTS = ["length", "byteorder", "signed"]
FROM_ARGUMENTS = ["bytes", "byteorder", "signed"]
MAKETRANS = (
    "`str.maketrans` is written inside the call of `translate`, as `s.translate(str.maketrans(a, b))`, "
    "because CPython's table is a dict of numbers that typethon does not build"
)


INT_METHODS: dict[str, Native] = {
    "bit_length": Native((), INT, "tt_int_bit_length"),
    "bit_count": Native((), INT, "tt_int_bit_count"),
    "conjugate": Native((), INT, "tt_int_same"),
    "$real": Native((), INT, "tt_int_same"),
    "$numerator": Native((), INT, "tt_int_same"),
    "$imag": Native((), INT, "tt_int_zero"),
    "$denominator": Native((), INT, "tt_int_one"),
}
if sys.version_info >= (3, 12):
    INT_METHODS["is_integer"] = Native((), BOOL, "tt_int_true")
FLOAT_METHODS: dict[str, Native] = {
    "is_integer": Native((), BOOL, "tt_float_is_integer"),
    "hex": Native((), STR, "tt_float_hex"),
    "conjugate": Native((), FLOAT, "tt_float_same"),
    "$real": Native((), FLOAT, "tt_float_same"),
    "$imag": Native((), FLOAT, "tt_float_zero"),
}
RATIO = "as_integer_ratio"
INT_NAMES = {*INT_METHODS, RATIO, "to_bytes"}
FLOAT_NAMES = {*FLOAT_METHODS, RATIO}


def byte_order(node: ast.expr | None) -> int:
    if node is None:
        return BYTE_ORDERS["big"]
    text = string_literal(node)
    if text in BYTE_ORDERS:
        return BYTE_ORDERS[text]
    raise error_at(
        node,
        Code.INVALID_ARGUMENTS,
        '`byteorder` must be the string literal "little" or "big", as typethon picks the order when it compiles',
    )


def demand(e: ast.Call, given: Container[str], names: Iterable[str], what: str) -> None:
    missing = next((name for name in names if name not in given), None)
    if missing is not None:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} is missing argument `{missing}`")


class NumberMethods(CheckContext):
    calls: dict[ast.Call, CallTarget]
    arguments: dict[ast.Call, list[ast.expr]]
    receivers: set[ast.Call]

    def int_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
        return self.number_method(e, f, name, recv, INT_METHODS)

    def float_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
        return self.number_method(e, f, name, recv, FLOAT_METHODS)

    def number_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type, table: dict[str, Native]) -> Type:
        self.receive(f.value, recv, Mode.READ)
        what = f"`{name}`"
        if name == RATIO:
            self.args(e, [], what)
            self.calls[e] = Intrinsic.AS_INTEGER_RATIO
            return TupleT((INT, INT))
        if name == "to_bytes":
            return self.int_to_bytes(e, what)
        if name not in table:
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"`{show(recv)}` has no method `{name}` in typethon")
        sig = table[name]
        self.read_all(e, sig.params, what)
        return self.extern(e, sig)

    def byte_arguments(self, e: ast.Call, names: list[str], first: Type, what: str) -> None:
        if len(e.args) > 2:
            raise error_at(
                e,
                Code.INVALID_ARGUMENTS,
                f"{what} takes two positional arguments, and `signed` by keyword, as CPython's does",
            )
        given = self.keyword_values(e, names, what, 2)
        demand(e, given, names[:1], what)
        order = placed(ast.Constant(byte_order(given.get("byteorder"))), e)
        signed = given.get("signed") or placed(ast.Constant(False), e)
        self.arguments[e] = [given[names[0]], order, signed]
        self.args(e, [(first, Mode.READ), (INT, Mode.READ), (BOOL, Mode.READ)], what)

    def int_to_bytes(self, e: ast.Call, what: str) -> Type:
        self.byte_arguments(e, BYTES_ARGUMENTS, INT, what)
        self.calls[e] = Extern("tt_int_to_bytes")
        return BYTES

    def int_static(self, e: ast.Call, f: ast.Attribute) -> Type:
        if f.attr != "from_bytes":
            raise error_at(
                f, Code.UNRESOLVED_ATTRIBUTE, f"`int.{f.attr}` is not supported; typethon has `int.from_bytes`"
            )
        self.byte_arguments(e, FROM_ARGUMENTS, BYTES, "`int.from_bytes`")
        self.calls[e] = Extern("tt_int_from_bytes")
        return INT

    def float_static(self, e: ast.Call, f: ast.Attribute) -> Type:
        if f.attr != "fromhex":
            raise error_at(
                f, Code.UNRESOLVED_ATTRIBUTE, f"`float.{f.attr}` is not supported; typethon has `float.fromhex`"
            )
        if e.keywords:
            raise error_at(e, Code.INVALID_ARGUMENTS, "`float.fromhex` takes no keyword arguments")
        self.args(e, [(STR, Mode.READ)], "`float.fromhex`")
        self.calls[e] = Extern("tt_float_fromhex")
        return FLOAT

    def str_static(self, e: ast.Call, f: ast.Attribute) -> Type:
        if f.attr == "maketrans":
            raise error_at(f, Code.UNSUPPORTED_SYNTAX, MAKETRANS, help_only("write `s.translate(str.maketrans(a, b))`"))
        raise error_at(
            f,
            Code.UNRESOLVED_ATTRIBUTE,
            f"`str.{f.attr}` is not supported; call the method on a string",
            help_only(f"write `text.{f.attr}(...)`"),
        )

    def number_attribute(self, e: ast.Attribute, base: Type) -> Type | None:
        table = INT_METHODS if base == INT else FLOAT_METHODS
        if base not in (INT, FLOAT) or not isinstance(e.ctx, ast.Load) or f"${e.attr}" not in table:
            return None
        call = called_method(e.value, f"${e.attr}", [], e)
        return self.rewritten_call(e, call)

    def extern(self, e: ast.Call, found: Native) -> Type:
        self.calls[e] = Extern(found.c)
        return found.result

    def rewritten_call(self, e: ast.expr, call: ast.Call) -> Type:
        write_as(call, e)
        t = self.expr(call, None, Mode.OWN)
        self.rewrites[e] = Rewrite(call)
        return t

    def read_all(self, e: ast.Call, params: Iterable[Type], what: str) -> None:
        self.args(e, [(p, Mode.READ) for p in params], what)
