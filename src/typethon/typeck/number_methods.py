import ast
import sys

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.lowering.keywords import matched_call
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.natives import Native
from typethon.middle.program import Extern
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, STR, Mode, TupleT, Type, show
from typethon.syntax.arguments import Parameters
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import string_literal
from typethon.typeck.arguments import extern, read_all, typed_arguments
from typethon.typeck.method_calls import receive
from typethon.typeck.state import FnCtxt

BYTE_ORDERS = {"little": 1, "big": 0}
BYTES_ARGUMENTS = ["length", "byteorder", "signed"]
FROM_ARGUMENTS = ["bytes", "byteorder", "signed"]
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


def int_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
    return number_method(cx, e, f, recv, INT_METHODS)


def float_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
    return number_method(cx, e, f, recv, FLOAT_METHODS)


def number_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type, table: dict[str, Native]) -> Type:
    receive(cx, f.value, recv, Mode.READ)
    name, what = f.attr, f"`{f.attr}`"
    if name == RATIO:
        typed_arguments(cx, e, [], what)
        cx.calls[e] = Intrinsic.AS_INTEGER_RATIO
        return TupleT((INT, INT))
    if name == "to_bytes":
        return int_to_bytes(cx, e, what)
    if name not in table:
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"`{show(recv)}` has no method `{name}` in typethon")
    sig = table[name]
    read_all(cx, e, sig.params, what)
    return extern(cx, e, sig)


def byte_arguments(cx: FnCtxt, e: ast.Call, names: list[str], first: Type, what: str) -> None:
    if len(e.args) > 2:
        raise error_at(
            e,
            Code.INVALID_ARGUMENTS,
            f"{what} takes two positional arguments, and `signed` by keyword, as CPython's does",
        )
    given = matched_call(e, Parameters(names, 2, required=names[:1]), what).given
    order = placed(ast.Constant(byte_order(given.get("byteorder"))), e)
    signed = given.get("signed") or placed(ast.Constant(False), e)
    cx.arguments[e] = [given[names[0]], order, signed]
    typed_arguments(cx, e, [(first, Mode.READ), (INT, Mode.READ), (BOOL, Mode.READ)], what)


def int_to_bytes(cx: FnCtxt, e: ast.Call, what: str) -> Type:
    byte_arguments(cx, e, BYTES_ARGUMENTS, INT, what)
    cx.calls[e] = Extern("tt_int_to_bytes")
    return BYTES


def int_static(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    if f.attr != "from_bytes":
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"`int.{f.attr}` is not supported; typethon has `int.from_bytes`")
    byte_arguments(cx, e, FROM_ARGUMENTS, BYTES, "`int.from_bytes`")
    cx.calls[e] = Extern("tt_int_from_bytes")
    return INT


def float_static(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    if f.attr != "fromhex":
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"`float.{f.attr}` is not supported; typethon has `float.fromhex`")
    if e.keywords:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`float.fromhex` takes no keyword arguments")
    typed_arguments(cx, e, [(STR, Mode.READ)], "`float.fromhex`")
    cx.calls[e] = Extern("tt_float_fromhex")
    return FLOAT
