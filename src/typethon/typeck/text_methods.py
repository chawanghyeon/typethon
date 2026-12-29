import ast
import codecs
import sys
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.conversions import STR_CASES, STR_PREDICATES
from typethon.middle.encoding_names import CODEC_ORDER
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import Extern, Gather
from typethon.middle.types import BOOL, BYTES, INT, JSONV, STR, ListT, Mode, TupleT, Type, VarTupleT, show
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.new_nodes import called
from typethon.typeck.arguments import bound_keywords, read_args, typed_argument, typed_arguments, typed_nth, value_fix
from typethon.typeck.iteration import dict_view, listed_argument, looped_argument
from typethon.typeck.method_calls import receive
from typethon.typeck.none_arguments import read_or_default, read_or_none
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_reads import typed_first

CODEC_ARGUMENTS = ("encoding", "errors")
CODECS = {name: number for number, name in enumerate(CODEC_ORDER)}
WIDE = CODECS["utf-8-sig"]
HANDLERS = {"strict": 0, "ignore": 1, "replace": 2, "backslashreplace": 4}
ENCODING_HANDLERS = {**HANDLERS, "xmlcharrefreplace": 3, "surrogateescape": 0, "surrogatepass": 0}
CODEC_INTRINSICS = {"encode": Intrinsic.ENCODE, "decode": Intrinsic.DECODE}
CODED = {"encode": Intrinsic.ENCODE_CODED, "decode": Intrinsic.DECODE_CODED}
NAMED_CODECS = {"encode": Intrinsic.ENCODE_NAMED, "decode": Intrinsic.DECODE_NAMED}
SPLITS = ("split", "rsplit")
SPLIT_PARAMS = ("sep", "maxsplit")
WHOLE = (0, sys.maxsize)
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
    if not required and len(e.args) == 1:
        return stripped(cx, e, name, text)
    given = len(e.args) > len(required)
    typed_arguments(cx, e, [(p, Mode.READ) for p in [*required, text][: len(required) + given]], f"`{name}`")
    cx.calls[e] = full if given else short
    return text


def stripped(cx: FnCtxt, e: ast.Call, name: str, text: Type) -> Type:
    _, full, short = STR_OPTIONAL[name]
    given = cx.arguments[e] = [a for a in e.args if not is_none(a)]
    if given:
        read_or_none(cx, given, 0, text, f"`{name}`")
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


def joined_text(cx: FnCtxt, e: ast.Call, text: Type) -> Type:
    generator = e.args[0] if len(e.args) == 1 and isinstance(e.args[0], ast.GeneratorExp) else None
    if generator is not None and text != STR:
        e.args = [placed(ast.ListComp(generator.elt, generator.generators), generator)]
    elif generator is not None:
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
        fix = typed_first(cx, e.args[0], ListT(STR)) if items == ListT(JSONV) and text == STR else None
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, what, fix)
    return text


def text_ranged(cx: FnCtxt, e: ast.Call, name: str, text: Type) -> Type:
    texts, ints, ret = STR_RANGED[name]
    what = f"`{name}`"
    if not texts <= len(e.args) <= texts + ints:
        raise error_at(
            e, Code.INVALID_ARGUMENTS, f"{what} takes {texts} to {texts + ints} arguments, got {len(e.args)}"
        )
    given = cx.arguments[e] = list(e.args)
    if texts and not (text == BYTES and ret == INT and one_byte(cx, given)):
        affix(cx, e.args[0], name in AFFIXES, what, text)
    for i in range(texts, len(given)):
        if texts:
            read_or_default(cx, given, i, WHOLE[i - texts], what)
        else:
            typed_argument(cx, given[i], (INT, Mode.READ), i, what)
    return text if ret == STR else ret


def one_byte(cx: FnCtxt, given: list[ast.expr]) -> bool:
    number = given[0]
    if cx.enter.expr(cx, number, BYTES, Mode.READ) not in (INT, BOOL):
        return False
    call = called("bytes", [number], number)
    cx.types[call], cx.calls[call], cx.arguments[call] = BYTES, Extern("tt_one_byte"), [number]
    cx.uses[call] = Mode.READ
    given[0] = call
    return True


def affix(cx: FnCtxt, a: ast.expr, several: bool, what: str, text: Type) -> None:
    tuples = VarTupleT(text)
    t = cx.enter.expr(cx, a, tuples if several and isinstance(a, ast.Tuple) else text, Mode.READ)
    if t != text and not (several and t == tuples):
        one = "a str" if text == STR else show(text)
        options = f"{one} or a `{show(tuples)}`" if several else one
        message = f"argument 1 of {what} must be {options}, got {show(t)}"
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, message, value_fix(cx, a, t, text))


def split_text(cx: FnCtxt, e: ast.Call, name: str, text: Type) -> Type:
    if len(e.args) > len(SPLIT_PARAMS):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes at most 2 arguments, got {len(e.args)}")
    what = f"`{name}`"
    given = bound_keywords(e, list(SPLIT_PARAMS), what)
    if "sep" in given and is_none(given["sep"]):
        del given["sep"]
    names = [p for p in SPLIT_PARAMS if p in given]
    passed = cx.arguments[e] = [given[p] for p in names]
    for i, p in enumerate(names):
        if p == "sep":
            read_or_none(cx, passed, i, text, what)
        else:
            typed_nth(cx, passed, i, (INT, Mode.READ), what)
    cx.calls[e] = Intrinsic(name)
    return ListT(text)


STR_HANDLERS: dict[str, Callable[..., Type]] = {"encode": str_encode, "splitlines": splitlines}
