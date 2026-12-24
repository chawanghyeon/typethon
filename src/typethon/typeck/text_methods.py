import ast
import codecs
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.conversions import STR_CASES, STR_PREDICATES
from typethon.middle.encoding_names import CODEC_ORDER
from typethon.middle.program import Extern, Gather, Intrinsic
from typethon.middle.types import BOOL, BYTES, INT, STR, ListT, Mode, TupleT, Type, VarTupleT, show
from typethon.syntax.astutil import placed
from typethon.syntax.calls import sole_argument
from typethon.syntax.expressions import is_none, named, string_literal
from typethon.typeck.arguments import bound_keywords, read_args, typed_argument, typed_arguments
from typethon.typeck.iteration import dict_view, listed_argument, looped_argument
from typethon.typeck.method_calls import receive
from typethon.typeck.state import FnCtxt

CODEC_ARGUMENTS = ("encoding", "errors")
CODECS = {name: number for number, name in enumerate(CODEC_ORDER)}
WIDE = CODECS["utf-8-sig"]
HANDLERS = {"strict": 0, "ignore": 1, "replace": 2}
ENCODING_HANDLERS = {**HANDLERS, "xmlcharrefreplace": 3}
CODEC_INTRINSICS = {"encode": Intrinsic.ENCODE, "decode": Intrinsic.DECODE}
CODED = {"encode": Intrinsic.ENCODE_CODED, "decode": Intrinsic.DECODE_CODED}
NAMED_CODECS = {"encode": Intrinsic.ENCODE_NAMED, "decode": Intrinsic.DECODE_NAMED}
SPLITS = ("split", "rsplit")
SPLIT_PARAMS = (("sep", STR), ("maxsplit", INT))
STR_OPTIONAL: dict[str, tuple[list[Type], Intrinsic, Intrinsic]] = {
    **{name: ([], Intrinsic(f"{name}_chars"), Intrinsic(name)) for name in ("strip", "lstrip", "rstrip")},
    **{name: ([INT], Intrinsic(name), Intrinsic(f"{name}_space")) for name in ("ljust", "rjust", "center")},
}
STR_SIGNATURES: dict[str, tuple[list[Type], Type]] = {
    **{name: ([], BOOL) for name in STR_PREDICATES},
    "removeprefix": ([STR], STR),
    "removesuffix": ([STR], STR),
    "zfill": ([INT], STR),
    **{name: ([], STR) for name in STR_CASES},
    "replace": ([STR, STR], STR),
    "partition": ([STR], TupleT((STR, STR, STR))),
    "rpartition": ([STR], TupleT((STR, STR, STR))),
}
AFFIXES = ("startswith", "endswith")
STR_RANGED: dict[str, tuple[int, int, Type]] = {
    **{name: (1, 2, INT) for name in ("find", "rfind", "index", "rindex", "count")},
    **{name: (1, 2, BOOL) for name in AFFIXES},
    "expandtabs": (0, 1, STR),
}
MAKETRANS = (
    "`str.maketrans` is written inside the call of `translate`, as `s.translate(str.maketrans(a, b))`, "
    "because CPython's table is a dict of numbers that typethon does not build"
)


def str_static(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    if f.attr == "maketrans":
        raise error_at(f, Code.UNSUPPORTED_SYNTAX, MAKETRANS, help_only("write `s.translate(str.maketrans(a, b))`"))
    raise error_at(
        f,
        Code.UNRESOLVED_ATTRIBUTE,
        f"`str.{f.attr}` is not supported; call the method on a string",
        help_only(f"write `text.{f.attr}(...)`"),
    )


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
            f"typethon supports the encodings utf-8, utf-16, ascii, latin-1 and cp1252, not '{text}'",
        )
    return CODECS[name]


def handler_number(node: ast.expr | None, handlers: dict[str, int] = HANDLERS) -> int:
    if node is None:
        return handlers["strict"]
    text = literal_text(node, "`errors`")
    if text not in handlers:
        *others, last = handlers
        raise error_at(
            node,
            Code.INVALID_ARGUMENTS,
            f"typethon supports the error handlers {', '.join(others)} and {last}, not '{text}'",
            help_only("a `str` holds Unicode text only; to keep every byte, work with the `bytes`"),
        )
    return handlers[text]


def codec_call(cx: FnCtxt, e: ast.Call, name: str) -> None:
    what = f"`{name}`"
    if len(e.args) > len(CODEC_ARGUMENTS):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes at most 2 arguments, got {len(e.args)}")
    given = bound_keywords(e, list(CODEC_ARGUMENTS), what)
    handlers = ENCODING_HANDLERS if name == "encode" else HANDLERS
    encoding = given.get("encoding")
    if encoding is None or string_literal(encoding) is not None:
        number = codec_number(encoding)
        codec, kind = placed(ast.Constant(number), e), INT
        calls = CODED if number >= WIDE else CODEC_INTRINSICS
    else:
        codec, kind, calls = encoding, STR, NAMED_CODECS
    handler = placed(ast.Constant(handler_number(given.get("errors"), handlers)), e)
    cx.arguments[e] = [codec, handler]
    typed_arguments(cx, e, [(kind, Mode.READ), (INT, Mode.READ)], what)
    cx.calls[e] = calls[name]


def str_encode(cx: FnCtxt, e: ast.Call) -> Type:
    codec_call(cx, e, "encode")
    return BYTES


def is_maketrans(e: ast.Call) -> bool:
    return isinstance(e.func, ast.Attribute) and e.func.attr == "maketrans" and named(e.func.value, ("str",))


def replaced_first(cx: FnCtxt, e: ast.Call, text: Type) -> Type:
    cx.calls[e] = Extern("tt_str_replace_first")
    return read_args(cx, e, "replace", ([text, text, INT], text))


def str_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
    receive(cx, f.value, recv, Mode.READ)
    if name in STR_HANDLERS:
        return STR_HANDLERS[name](cx, e)
    if name == "join":
        return joined_text(cx, e, STR)
    if name in SPLITS:
        return split_text(cx, e, name, STR)
    if name in STR_RANGED:
        return text_ranged(cx, e, name, STR)
    if name in STR_SIGNATURES:
        first = name == "replace" and len(e.args) > 2
        return replaced_first(cx, e, STR) if first else read_args(cx, e, name, STR_SIGNATURES[name])
    return text_optional(cx, e, name, STR)


def text_optional(cx: FnCtxt, e: ast.Call, name: str, text: Type) -> Type:
    required, full, short = STR_OPTIONAL[name]
    given = len(e.args) > len(required)
    typed_arguments(cx, e, [(p, Mode.READ) for p in [*required, text][: len(required) + given]], f"`{name}`")
    cx.calls[e] = full if given else short
    return text


def splitlines(cx: FnCtxt, e: ast.Call, text: Type = STR) -> Type:
    if len(e.args) > 1:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`splitlines` takes at most 1 argument, got {len(e.args)}")
    given = bound_keywords(e, ["keepends"], "`splitlines`", 1)
    cx.arguments[e] = list(given.values())
    typed_arguments(cx, e, [(BOOL, Mode.READ)] * len(given), "`splitlines`")
    cx.calls[e] = Intrinsic.SPLITLINES
    return ListT(text)


def translate(cx: FnCtxt, e: ast.Call) -> Type:
    table = sole_argument(e)
    if not isinstance(table, ast.Call) or not is_maketrans(table):
        raise error_at(
            e,
            Code.INVALID_ARGUMENTS,
            "`translate` takes `str.maketrans(a, b)` or `str.maketrans(a, b, deleted)` written inside the call",
            help_only("typethon does not build the table of numbers that CPython's `str.maketrans` returns"),
        )
    if not 2 <= len(table.args) <= 3 or table.keywords:
        message = "`str.maketrans` takes two strings, and a third with the characters to delete"
        raise error_at(table, Code.INVALID_ARGUMENTS, message)
    cx.arguments[e] = list(table.args)
    typed_arguments(cx, e, [(STR, Mode.READ)] * len(table.args), "`str.maketrans`")
    cx.calls[e] = Intrinsic.TRANSLATE
    return STR


def joined_text(cx: FnCtxt, e: ast.Call, text: Type) -> Type:
    generator = e.args[0] if len(e.args) == 1 and isinstance(e.args[0], ast.GeneratorExp) else None
    if generator is not None and text != STR:
        raise error_at(
            generator,
            Code.INVALID_ARGUMENT_TYPE,
            f"`join` of {show(text)} takes a `list[{show(text)}]`, not a generator",
            help_only("write the generator as a list comprehension in `[...]`"),
        )
    if generator is not None:
        cx.generators[generator] = Gather.JOIN
        cx.enter.expr(cx, generator, None, Mode.OWN)
        return STR
    if len(e.args) != 1:
        typed_arguments(cx, e, [(ListT(text), Mode.READ)], "`join`")
    if dict_view(cx, e.args[0]) is not None:
        e.args = [listed_argument(cx, e.args[0], "join")]
    cx.pinned.add(e.args[0])
    items = cx.enter.expr(cx, e.args[0], ListT(text), Mode.READ)
    if not isinstance(items, ListT) and text == STR:
        return cx.enter.expr(cx, looped_argument(cx, e, items, Gather.JOIN), None, Mode.OWN)
    if not isinstance(items, ListT) or items.elem != text:
        what = f"`join` takes {show(text)} items, got {show(items)}"
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, what)
    return text


def text_ranged(cx: FnCtxt, e: ast.Call, name: str, text: Type) -> Type:
    texts, ints, ret = STR_RANGED[name]
    what = f"`{name}`"
    if not texts <= len(e.args) <= texts + ints:
        raise error_at(
            e, Code.INVALID_ARGUMENTS, f"{what} takes {texts} to {texts + ints} arguments, got {len(e.args)}"
        )
    if texts:
        affix(cx, e.args[0], name in AFFIXES, what, text)
    for i, a in enumerate(e.args[texts:], texts):
        typed_argument(cx, a, (INT, Mode.READ), i, what)
    return text if ret == STR else ret


def affix(cx: FnCtxt, a: ast.expr, several: bool, what: str, text: Type) -> None:
    tuples = VarTupleT(text)
    t = cx.enter.expr(cx, a, tuples if several and isinstance(a, ast.Tuple) else text, Mode.READ)
    if t != text and not (several and t == tuples):
        one = "a str" if text == STR else show(text)
        options = f"{one} or a `{show(tuples)}`" if several else one
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"argument 1 of {what} must be {options}, got {show(t)}")


def split_text(cx: FnCtxt, e: ast.Call, name: str, text: Type) -> Type:
    if len(e.args) > len(SPLIT_PARAMS):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes at most 2 arguments, got {len(e.args)}")
    given = bound_keywords(e, [p for p, _ in SPLIT_PARAMS], f"`{name}`")
    passed = [(given[p], text if t == STR else t) for p, t in SPLIT_PARAMS if p in given and not is_none(given[p])]
    cx.arguments[e] = [a for a, _ in passed]
    typed_arguments(cx, e, [(t, Mode.READ) for _, t in passed], f"`{name}`")
    cx.calls[e] = Intrinsic(name)
    return ListT(text)


STR_HANDLERS: dict[str, Callable[..., Type]] = {"encode": str_encode, "splitlines": splitlines, "translate": translate}
