import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.keywords import matched_call
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import CallTarget, Extern
from typethon.middle.types import BOOL, BYTES, INT, STR, Mode, TupleT, Type, show
from typethon.syntax.arguments import Parameters
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none
from typethon.typeck.arguments import bound_keywords, read_args, typed_arguments, typed_nth
from typethon.typeck.method_calls import receive
from typethon.typeck.none_arguments import read_or_default
from typethon.typeck.state import FnCtxt
from typethon.typeck.text_methods import (
    codec_call,
    joined_text,
    replaced_first,
    split_text,
    splitlines,
    text_optional,
    text_ranged,
)

BYTES_SIGNATURES: dict[str, tuple[list[Type], Type]] = {
    "upper": ([], BYTES),
    "lower": ([], BYTES),
    "replace": ([BYTES, BYTES], BYTES),
    "zfill": ([INT], BYTES),
    "partition": ([BYTES], TupleT((BYTES,) * 3)),
    "rpartition": ([BYTES], TupleT((BYTES,) * 3)),
}
BYTES_EXTERNS: dict[str, tuple[list[Type], Type, str]] = {
    "removeprefix": ([BYTES], BYTES, "tt_bytes_without_prefix"),
    "removesuffix": ([BYTES], BYTES, "tt_bytes_without_suffix"),
    **{name: ([], BYTES, f"tt_bytes_{name}") for name in ("title", "capitalize", "swapcase")},
    **{
        name: ([], BOOL, f"tt_bytes_is_{name.removeprefix('is')}")
        for name in ("isalpha", "isdigit", "isalnum", "isspace", "islower", "isupper", "istitle", "isascii")
    },
}
BYTES_TEXT: dict[str, Callable[[FnCtxt, ast.Call, str, Type], Type]] = {
    **dict.fromkeys(("strip", "lstrip", "rstrip", "ljust", "rjust", "center"), text_optional),
    **dict.fromkeys(("split", "rsplit"), split_text),
    **dict.fromkeys(("find", "rfind", "index", "rindex", "count"), text_ranged),
    **dict.fromkeys(("startswith", "endswith", "expandtabs"), text_ranged),
}
BYTES_STATICS: dict[str, tuple[list[Type], CallTarget]] = {
    "fromhex": ([STR], Intrinsic.FROMHEX),
    "maketrans": ([BYTES, BYTES], Extern("tt_bytes_maketrans")),
}
HEX_ARGUMENTS = ["sep", "bytes_per_sep"]
SAME_BYTES = bytes(range(256))


def bytes_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
    if name not in BYTES_METHODS:
        raise error_at(
            f,
            Code.UNRESOLVED_ATTRIBUTE,
            f"`bytes` has no method `{name}` in typethon",
            help_only(f"it has {', '.join(sorted(BYTES_METHODS))}"),
        )
    receive(cx, f.value, BYTES, Mode.READ)
    if name in BYTES_EXTERNS:
        params, result, c = BYTES_EXTERNS[name]
        cx.calls[e] = Extern(c)
        return read_args(cx, e, name, (params, result))
    if name in BYTES_TEXT:
        return BYTES_TEXT[name](cx, e, name, BYTES)
    if name == "replace" and len(e.args) > 2:
        return replaced_first(cx, e, BYTES)
    if name in BYTES_HANDLERS:
        return BYTES_HANDLERS[name](cx, e)
    cx.calls[e] = Intrinsic(name)
    return read_args(cx, e, name, BYTES_SIGNATURES[name])


def bytes_decode(cx: FnCtxt, e: ast.Call) -> Type:
    codec_call(cx, e, "decode")
    return STR


def bytes_hex(cx: FnCtxt, e: ast.Call) -> Type:
    if not e.args and not e.keywords:
        cx.calls[e] = Intrinsic.BYTES_HEX
        return STR
    what = "`hex`"
    given = matched_call(e, Parameters(HEX_ARGUMENTS, required=HEX_ARGUMENTS[:1]), what).given
    cx.arguments[e] = [given["sep"], given.get("bytes_per_sep") or placed(ast.Constant(1), e)]
    sep, _ = typed_arguments(cx, e, [(None, Mode.READ), (INT, Mode.READ)], what)
    if sep not in (STR, BYTES):
        message = f"argument 1 of {what} must be str or bytes, got {show(sep)}"
        raise error_at(given["sep"], Code.INVALID_ARGUMENT_TYPE, message)
    cx.calls[e] = Extern("tt_bytes_hex_by_str" if sep == STR else "tt_bytes_hex_by_bytes")
    return STR


def bytes_join(cx: FnCtxt, e: ast.Call) -> Type:
    return joined_text(cx, e, BYTES)


def bytes_splitlines(cx: FnCtxt, e: ast.Call) -> Type:
    return splitlines(cx, e, BYTES)


def bytes_translate(cx: FnCtxt, e: ast.Call) -> Type:
    what = "`translate`"
    if not 1 <= len(e.args) <= 2:
        message = f"{what} of bytes takes a table of 256 bytes or None, and the bytes to `delete`"
        advice = help_only("write `data.translate(bytes.maketrans(a, b))`")
        raise error_at(e, Code.INVALID_ARGUMENTS, message, advice)
    given = bound_keywords(e, ["table", "delete"], what)
    table, drop = given["table"], given.get("delete") or placed(ast.Constant(b""), e)
    plain = is_none(table)
    passed = cx.arguments[e] = [drop] if plain else [table, drop]
    if not plain:
        read_or_default(cx, passed, 0, SAME_BYTES, what)
    typed_nth(cx, passed, len(passed) - 1, (BYTES, Mode.READ), what)
    cx.calls[e] = Extern("tt_bytes_without" if plain else "tt_bytes_translate")
    return BYTES


def bytes_static(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    if f.attr not in BYTES_STATICS:
        raise error_at(
            f,
            Code.UNRESOLVED_ATTRIBUTE,
            f"`bytes.{f.attr}` is not supported; typethon has `bytes.fromhex` and `bytes.maketrans`",
        )
    params, cx.calls[e] = BYTES_STATICS[f.attr]
    typed_arguments(cx, e, [(p, Mode.READ) for p in params], f"`bytes.{f.attr}`")
    return BYTES


BYTES_HANDLERS: dict[str, Callable[[FnCtxt, ast.Call], Type]] = {
    "hex": bytes_hex,
    "join": bytes_join,
    "decode": bytes_decode,
    "splitlines": bytes_splitlines,
    "translate": bytes_translate,
}
BYTES_METHODS = {*BYTES_SIGNATURES, *BYTES_EXTERNS, *BYTES_TEXT, *BYTES_HANDLERS}
