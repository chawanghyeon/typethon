import ast
import codecs

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.program import CallTarget, Extern, Intrinsic
from typethon.middle.types import BOOL, BYTES, INT, STR, Mode, TupleT, Type
from typethon.syntax.astutil import is_none, placed, string_literal
from typethon.typeck.number_methods import NumberMethods

CODEC_ARGUMENTS = ("encoding", "errors")
CODECS = {"utf-8": 0, "ascii": 1, "iso8859-1": 2}
HANDLERS = {"strict": 0, "ignore": 1, "replace": 2}
BYTES_SIGNATURES: dict[str, tuple[list[Type], Type]] = {
    "upper": ([], BYTES),
    "lower": ([], BYTES),
    "replace": ([BYTES, BYTES], BYTES),
    "hex": ([], STR),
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
BYTES_TEXT = {
    **dict.fromkeys(("strip", "lstrip", "rstrip", "ljust", "rjust", "center"), "text_optional"),
    **dict.fromkeys(("split", "rsplit"), "split"),
    **dict.fromkeys(("find", "rfind", "index", "rindex", "count"), "text_ranged"),
    **dict.fromkeys(("startswith", "endswith", "expandtabs"), "text_ranged"),
}
BYTES_HANDLERS = ("join", "decode", "splitlines", "translate")
BYTES_STATICS: dict[str, tuple[list[Type], CallTarget]] = {
    "fromhex": ([STR], Intrinsic.FROMHEX),
    "maketrans": ([BYTES, BYTES], Extern("tt_bytes_maketrans")),
}
BYTES_METHODS = {*BYTES_SIGNATURES, *BYTES_EXTERNS, *BYTES_TEXT, *BYTES_HANDLERS}
BYTES_INTRINSICS = {"hex": Intrinsic.BYTES_HEX}
CODEC_INTRINSICS = {"encode": Intrinsic.ENCODE, "decode": Intrinsic.DECODE}


def literal_text(node: ast.expr, what: str) -> str:
    text = string_literal(node)
    if text is not None:
        return text
    raise error_at(
        node,
        Code.INVALID_ARGUMENT_TYPE,
        f"{what} must be a string literal, as typethon picks the codec when it compiles",
    )


def codec_number(node: ast.expr | None) -> int:
    if node is None:
        return CODECS["utf-8"]
    text = literal_text(node, "the encoding")
    try:
        name = codecs.lookup(text).name
    except (LookupError, ValueError):
        raise error_at(node, Code.INVALID_ARGUMENTS, f"unknown encoding '{text}'") from None
    if name not in CODECS:
        raise error_at(
            node,
            Code.INVALID_ARGUMENTS,
            f"typethon supports the encodings utf-8, ascii and latin-1, not '{text}'",
        )
    return CODECS[name]


def handler_number(node: ast.expr | None) -> int:
    if node is None:
        return HANDLERS["strict"]
    text = literal_text(node, "`errors`")
    if text not in HANDLERS:
        raise error_at(
            node,
            Code.INVALID_ARGUMENTS,
            f"typethon supports the error handlers strict, ignore and replace, not '{text}'",
            help_only("a `str` holds Unicode text only; to keep every byte, work with the `bytes`"),
        )
    return HANDLERS[text]


class ByteMethods(NumberMethods):
    calls: dict[ast.Call, CallTarget]
    arguments: dict[ast.Call, list[ast.expr]]

    def codec_call(self, e: ast.Call, name: str) -> None:
        what = f"`{name}`"
        if len(e.args) > len(CODEC_ARGUMENTS):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes at most 2 arguments, got {len(e.args)}")
        given = self.keyword_values(e, list(CODEC_ARGUMENTS), what)
        chosen = (codec_number(given.get("encoding")), handler_number(given.get("errors")))
        self.arguments[e] = [placed(ast.Constant(n), e) for n in chosen]
        self.args(e, [(INT, Mode.READ), (INT, Mode.READ)], what)
        self.calls[e] = CODEC_INTRINSICS[name]

    def str_encode(self, e: ast.Call) -> Type:
        self.codec_call(e, "encode")
        return BYTES

    def bytes_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
        if name not in BYTES_METHODS:
            raise error_at(
                f,
                Code.UNRESOLVED_ATTRIBUTE,
                f"`bytes` has no method `{name}` in typethon",
                help_only(f"it has {', '.join(sorted(BYTES_METHODS))}"),
            )
        self.receive(f.value, BYTES, Mode.READ)
        if name in BYTES_EXTERNS:
            params, result, c = BYTES_EXTERNS[name]
            self.calls[e] = Extern(c)
            return self.read_args(e, name, (params, result))
        if name in BYTES_TEXT:
            return getattr(self, BYTES_TEXT[name])(e, name, BYTES)
        if name in BYTES_HANDLERS:
            return getattr(self, f"bytes_{name}")(e)
        self.calls[e] = BYTES_INTRINSICS.get(name) or Intrinsic(name)
        return self.read_args(e, name, BYTES_SIGNATURES[name])

    def bytes_decode(self, e: ast.Call) -> Type:
        self.codec_call(e, "decode")
        return STR

    def bytes_join(self, e: ast.Call) -> Type:
        return self.joined(e, BYTES)

    def bytes_splitlines(self, e: ast.Call) -> Type:
        return self.splitlines(e, BYTES)

    def bytes_translate(self, e: ast.Call) -> Type:
        what = "`translate`"
        if not 1 <= len(e.args) <= 2:
            message = f"{what} of bytes takes a table of 256 bytes or None, and the bytes to `delete`"
            advice = help_only("write `data.translate(bytes.maketrans(a, b))`")
            raise error_at(e, Code.INVALID_ARGUMENTS, message, advice)
        given = self.keyword_values(e, ["table", "delete"], what)
        table, drop = given["table"], given.get("delete") or placed(ast.Constant(b""), e)
        plain = is_none(table)
        self.arguments[e] = [drop] if plain else [table, drop]
        self.args(e, [(BYTES, Mode.READ)] * len(self.arguments[e]), what)
        self.calls[e] = Extern("tt_bytes_without" if plain else "tt_bytes_translate")
        return BYTES

    def bytes_static(self, e: ast.Call, f: ast.Attribute) -> Type:
        if f.attr not in BYTES_STATICS:
            raise error_at(
                f,
                Code.UNRESOLVED_ATTRIBUTE,
                f"`bytes.{f.attr}` is not supported; typethon has `bytes.fromhex` and `bytes.maketrans`",
            )
        params, self.calls[e] = BYTES_STATICS[f.attr]
        self.args(e, [(p, Mode.READ) for p in params], f"`bytes.{f.attr}`")
        return BYTES
