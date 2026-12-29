import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Fix, error_at
from typethon.lowering.file_lowering import PRINT_KEYWORDS, PRINT_SHAPE
from typethon.middle.conversions import PAIRED, conversion, shown
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import DerivedFn, Rewrite
from typethon.middle.special import CONVERTING
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    JSONV,
    NONE,
    NUMBER,
    STR,
    ClassT,
    DynT,
    ListT,
    Mode,
    OptT,
    Type,
    UnionT,
    plain,
    printable,
    show,
    sized,
    zero_is_false,
)
from typethon.syntax.arguments import with_defaults
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none
from typethon.syntax.new_nodes import loaded
from typethon.typeck.arguments import no_keywords, typed_arguments
from typethon.typeck.enum_calls import held_value, lifted_text
from typethon.typeck.float_starts import all_floats
from typethon.typeck.iteration import dict_view, listed_argument, listed_over, loopable
from typethon.typeck.lineage import method_named
from typethon.typeck.method_calls import operator_call
from typethon.typeck.narrowing import held_members
from typethon.typeck.none_asserts import held_help
from typethon.typeck.shown import args_shown, require_shown
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_reads import typed_first

SIZED_BUILTINS = {"len": (Intrinsic.LEN, INT), "bool": (Intrinsic.NONEMPTY, BOOL)}
PRINT_DEFAULTS = {"sep": " ", "end": "\n"}


def number_held(cx: FnCtxt, e: ast.Call, name: str, t: Type) -> Type | None:
    result = {"float": FLOAT, "int": INT}.get(name)
    if result is None or not isinstance(t, UnionT):
        return None
    if not {plain(m) for m in held_members(cx, e.args[0], t)} <= {INT, FLOAT, BOOL, STR, BYTES}:
        return None
    cx.calls[e] = DerivedFn(NUMBER)
    return result


def pow_mod(cx: FnCtxt, e: ast.Call) -> Type:
    no_keywords(e)
    if len(e.args) != 3:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`pow` takes two arguments, or three ints with a modulus")
    typed_arguments(cx, e, [(INT, Mode.READ)] * 3, "`pow`")
    cx.calls[e] = Intrinsic.POW_MOD
    return INT


def object_builtin(cx: FnCtxt, e: ast.Call, name: str, t: ClassT | DynT) -> Type | None:
    if name in SIZED_BUILTINS:
        return sized_object(cx, e, name, t)
    number = t.rules.number if isinstance(t, ClassT) else None
    key = number.hash if number is not None else t.rules.key if isinstance(t, ClassT) else ""
    method = key if name == "hash" and key else CONVERTING.get(name)
    return None if method is None else converted_object(cx, e, method, t)


def converted_object(cx: FnCtxt, e: ast.Call, method: str, t: ClassT | DynT) -> Type | None:
    if method_named(cx, t, method) is None:
        return None
    call, ret = operator_call(cx, e, method, e.args, t)
    cx.rewrites[e] = Rewrite(call)
    return ret


def sized_object(cx: FnCtxt, e: ast.Call, name: str, t: ClassT | DynT) -> Type | None:
    wanted = [("__bool__", False), ("__len__", True)] if name == "bool" else [("__len__", True)]
    for method, counted in wanted:
        if method_named(cx, t, method) is None:
            continue
        call, ret = operator_call(cx, e, method, [e.args[0]], t)
        cx.rewrites[e] = Rewrite(call, nonzero=counted and name == "bool", length=counted)
        return BOOL if name == "bool" else ret
    return None


def typed_side(cx: FnCtxt, e: ast.Call, left: Type, right: Type) -> Fix | None:
    if (left == JSONV) is (right == JSONV):
        return None
    side, other = (e.args[0], right) if left == JSONV else (e.args[1], left)
    return typed_first(cx, side, STR if other == STR else None)


def typed_builtin(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if name == "print":
        return print_arguments(cx, e)
    intrinsic = Intrinsic(name)
    if len(e.args) == 2 and name in PAIRED:
        left, right = typed_arguments(cx, e, [(None, Mode.READ), (None, Mode.READ)], f"`{name}`")
        made = converted_object(cx, e, CONVERTING.get(name, ""), left) if isinstance(left, ClassT | DynT) else None
        if made is not None:
            return made
        if name not in EXTREMES:
            left, right = held_value(cx, e.args[0], left), held_value(cx, e.args[1], right)
        found = conversion(intrinsic, left, right)
        if found is None:
            text = f"`{name}` does not take {show(left)} and {show(right)}"
            fix = all_floats(cx, e, name) if {left, right} == {INT, FLOAT} else typed_side(cx, e, left, right)
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, text, fix)
        return found.result
    view = dict_view(cx, e.args[0]) if name == "len" and e.args else None
    e.args = e.args if view is None else [view[1].value]
    cx.pinned |= set(e.args) if name == "len" else set()
    t = byte_items(cx, e) if intrinsic is Intrinsic.BYTES else only_argument(cx, e, name)
    spoken = lifted_text(cx, e.args[0], t) if intrinsic is Intrinsic.STR else None
    if spoken is not None:
        e.args[0] = spoken
        return typed_builtin(cx, e, name)
    return builtin_result(cx, e, name, t)


def args_as_text(cx: FnCtxt, e: ast.Call, name: str) -> str:
    text = args_shown(cx, e.args[0]) if name in ("str", "repr") and len(e.args) == 1 else None
    if text is None:
        return name
    e.func, e.args = loaded("str", e.func), [text]
    return "str"


def only_argument(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    cx.mixed |= set(e.args)
    [given] = typed_arguments(cx, e, [(None, Mode.READ)], f"`{name}`")
    return given


def byte_items(cx: FnCtxt, e: ast.Call) -> Type:
    e.args = [listed_argument(cx, a, "bytes") for a in e.args]
    cx.pinned |= set(e.args)
    given = only_argument(cx, e, "bytes")
    written = isinstance(given, ClassT | DynT) and method_named(cx, given, CONVERTING["bytes"]) is not None
    if written or conversion(Intrinsic.BYTES, given) is not None or not loopable(cx, given):
        return given
    listed = listed_over(cx, e.args[0], given, "bytes")
    if cx.enter.expr(cx, listed, None, Mode.READ) != ListT(INT):
        return given
    e.args = [listed]
    return ListT(INT)


SHOWING = ("str", "repr")
EXTREMES = ("min", "max")


def builtin_result(cx: FnCtxt, e: ast.Call, name: str, t: Type) -> Type:
    intrinsic = Intrinsic(name)
    found = object_builtin(cx, e, name, t) if isinstance(t, ClassT | DynT) else number_held(cx, e, name, t)
    if found is not None:
        return found
    if name == "len" and held_value(cx, e.args[0], t) == STR:
        t = STR
    if (name in SIZED_BUILTINS and sized(t)) or (name == "bool" and zero_is_false(t)):
        intrinsic, result = SIZED_BUILTINS[name]
        cx.calls[e] = intrinsic
        return result
    converted = conversion(intrinsic, t if name in SHOWING else held_value(cx, e.args[0], t))
    if converted is not None:
        return converted.result
    if name == "bool" and isinstance(t, OptT | UnionT):
        return truth_held(cx, e)
    if shown(intrinsic, t):
        require_shown(cx, t, e.args[0], Code.INVALID_ARGUMENT_TYPE, "repr" if intrinsic is Intrinsic.REPR else "str")
        return STR
    raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{name}` does not take {show(t)}", held_help(cx, e.args[0], t))


def truth_held(cx: FnCtxt, e: ast.Call) -> Type:
    chosen = placed(ast.IfExp(e.args[0], ast.Constant(True), ast.Constant(False)), e)
    cx.rewrites[e] = Rewrite(chosen)
    return cx.enter.expr(cx, chosen, BOOL, Mode.READ)


def print_arguments(cx: FnCtxt, e: ast.Call) -> Type:
    for k, given in enumerate(e.args):
        text = placed(ast.Constant("None"), given) if is_none(given) else given
        arg = e.args[k] = args_shown(cx, text) or text
        cx.mixed.add(arg)
        t = cx.enter.expr(cx, arg, None, Mode.READ)
        spoken = lifted_text(cx, arg, t)
        a = arg
        if spoken is not None:
            a = e.args[k] = spoken
            t = cx.enter.expr(cx, a, None, Mode.READ)
        if not printable(t) and t != EXCEPTION:
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"cannot print {show(t)}")
        require_shown(cx, t, a, Code.INVALID_ARGUMENT_TYPE)
    print_keywords(cx, e)
    return NONE


def print_keywords(cx: FnCtxt, e: ast.Call) -> None:
    names = [kw.arg for kw in e.keywords]
    if len(set(names)) != len(names) or not set(names) <= set(PRINT_KEYWORDS):
        raise error_at(e, Code.INVALID_ARGUMENTS, PRINT_SHAPE)
    if alone := {"file", "flush"} & set(names):
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"`print(..., {min(alone)}=...)` is a statement of its own")
    given = {kw.arg: kw.value for kw in e.keywords}
    separators: list[ast.expr] = []
    for name, value in with_defaults(given, PRINT_DEFAULTS, e).items():
        if cx.enter.expr(cx, value, STR, Mode.READ) != STR:
            raise error_at(value, Code.INVALID_ARGUMENT_TYPE, f"`{name}` must be a str")
        separators.append(value)
    cx.arguments[e] = [*e.args, *separators]
