import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.lowering.builtin_lowering import FORMAT_NATIVE, FORMATTED
from typethon.middle.format_spec import field, wrap_field
from typethon.middle.special import FORMAT, family, method_of
from typethon.middle.types import (
    EXCEPTION,
    FLOAT,
    JSONV,
    SCALARS,
    STR,
    ClassT,
    DynT,
    EnumT,
    Mode,
    OpaqueT,
    Type,
    UnionT,
    parted,
    printable,
    show,
)
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.new_nodes import called, called_method
from typethon.typeck.enum_calls import lifted_text
from typethon.typeck.lineage import method_named
from typethon.typeck.narrowing import end_picked
from typethon.typeck.none_asserts import held_help
from typethon.typeck.operators import held_value
from typethon.typeck.shown import args_shown, require_shown
from typethon.typeck.state import FnCtxt


def literal_spec(spec: ast.expr | None) -> str | None:
    if spec is None:
        return ""
    parts = [p.value for p in spec.values if isinstance(p, ast.Constant)] if isinstance(spec, ast.JoinedStr) else []
    written = isinstance(spec, ast.JoinedStr) and len(parts) == len(spec.values)
    return "".join(map(str, parts)) if written else None


def format_by_method(v: ast.FormattedValue, method: str) -> None:
    text, spec = literal_spec(v.format_spec), v.format_spec
    if spec is None or text is not None:
        spec = placed(ast.Constant(text), spec or v)
    wrap_field(v, called_method(v.value, method, [spec], v.value))
    v.format_spec = None


def reject_subclass_format(cx: FnCtxt, t: Type, node: ast.expr) -> None:
    for name in family(cx.classes, t) if isinstance(t, DynT) else []:
        if method_of(cx.funcs, name, FORMAT) is not None:
            assert isinstance(t, DynT)
            raise error_at(
                node,
                Code.INVALID_FORMAT,
                f"`{name}` formats its objects by its own `{FORMAT}`, and `{t.name}` has none for a call to reach",
                help_only(f"define `{FORMAT}(self, spec: str) -> str` in `{t.name}` too"),
            )


def formatted_by_type(cx: FnCtxt, v: ast.FormattedValue, t: Type) -> bool:
    if method_named(cx, t, FORMAT) is not None:
        format_by_method(v, FORMAT)
        return True
    reject_subclass_format(cx, t, v.value)
    if v.format_spec is None:
        return False
    if isinstance(t, OpaqueT) and t.rules.formatter:
        format_by_method(v, t.rules.formatter)
        return True
    held = isinstance(t, EnumT) and cx.enums[t.name].prints_value and not cx.enums[t.name].tools.text
    if held and literal_spec(v.format_spec) is None:
        wrap_field(v, placed(ast.Attribute(v.value, "value", ast.Load()), v.value))
        return True
    return False


def format_while_running(cx: FnCtxt, v: ast.FormattedValue, spec: ast.expr, t: Type, converted: bool) -> None:
    given = cx.enter.expr(cx, spec, STR, Mode.READ)
    if given != STR:
        raise error_at(spec, Code.INVALID_ARGUMENT_TYPE, f"a format spec is a `str`, not `{show(given)}`")
    if t not in FORMATTED and not converted:
        raise error_at(
            spec,
            Code.INVALID_FORMAT,
            f"{show(t)} takes a format spec written out in the code, as only `int`, `float`, `bool` and `str` "
            "read one while the program runs",
            help_only("write the spec out, or `!s` to format its text"),
        )
    if converted and t != STR:
        wrap_field(v, called("str", [v.value], v.value))
    wrap_field(v, called(FORMAT_NATIVE, [v.value, spec], v.value))
    v.format_spec, v.conversion = None, -1
    formatted(cx, v)


def refuse_spec(cx: FnCtxt, value: ast.expr, t: Type, spec: ast.expr) -> CompileError:
    if isinstance(t, UnionT):
        why = f"{show(t)} takes no format spec here, as each of its types reads a spec its own way"
    elif isinstance(t, ClassT | DynT) and t != JSONV:
        return error_at(
            spec,
            Code.INVALID_FORMAT,
            f"unsupported format string passed to {show(t)}.{FORMAT}",
            help_only(f"define `{FORMAT}(self, spec: str) -> str` in `{show(t)}`, or write `!s` to format its text"),
        )
    else:
        why = f"{show(t)} takes no format spec, as in CPython"
    return error_at(
        spec, Code.INVALID_FORMAT, why, held_help(cx, value, t) or help_only("write `!s` to format its text")
    )


def infer_JoinedStr(cx: FnCtxt, e: ast.JoinedStr, expected: Type | None, use: Mode) -> Type:
    for v in e.values:
        if isinstance(v, ast.FormattedValue):
            formatted(cx, v)
            end_picked(cx, v)
    return STR


def formatted(cx: FnCtxt, v: ast.FormattedValue) -> None:
    if v.conversion not in (-1, ord("s")):
        raise error_at(v, Code.INVALID_FORMAT, "an f-string field takes only the `!s` and `!r` conversions")
    text = args_shown(cx, v.value) if v.format_spec is None and v.value not in cx.lone else None
    if text is not None:
        wrap_field(v, text)
        v.conversion = ord("s")
    cx.mixed.add(v.value)
    t = cx.enter.expr(cx, v.value, None, Mode.READ)
    if v in cx.truncated and t == FLOAT:
        wrap_field(v, called("int", [v.value], v.value))
        t = cx.enter.expr(cx, v.value, None, Mode.READ)
    if v.conversion == -1 and formatted_by_type(cx, v, t):
        return formatted(cx, v)
    spoken = lifted_text(cx, v.value, t)
    if spoken is not None:
        wrap_field(v, spoken)
        t = cx.enter.expr(cx, spoken, None, Mode.READ)
    if v.conversion == -1 and isinstance(t, EnumT) and cx.enums[t.name].prints_value:
        t = held_value(cx, v.value, t)
    spec, compound = v.format_spec, t not in (*SCALARS, EXCEPTION) and not isinstance(t, OpaqueT)
    require_formatted(cx, v, t, compound)
    converted, text = compound or v.conversion == ord("s"), literal_spec(spec)
    if spec is not None and text is None:
        return format_while_running(cx, v, spec, t, converted)
    try:
        cx.formats[v] = field(t, converted, text or "")
    except ValueError as err:
        raise error_at(v, Code.INVALID_FORMAT, str(err)) from None


def require_formatted(cx: FnCtxt, v: ast.FormattedValue, t: Type, compound: bool) -> None:
    if v.value in cx.lone and parted(t):
        raise error_at(
            v.value,
            Code.INVALID_FORMAT,
            "`%` formats the items of a tuple, not the tuple",
            help_only(f"pass one value per field, as `% (a, b)`, or `% ({source_text(v.value)},)` to show the tuple"),
        )
    spec = v.format_spec
    if t == EXCEPTION and spec is not None:
        raise error_at(
            spec, Code.INVALID_FORMAT, "a caught exception takes no format spec, as CPython's exceptions do not"
        )
    if compound and not printable(t):
        raise error_at(v.value, Code.INVALID_FORMAT, f"an f-string field cannot show {show(t)}")
    require_shown(cx, t, v.value, Code.INVALID_FORMAT)
    if compound and spec is not None and v.conversion != ord("s") and not isinstance(t, EnumT):
        raise refuse_spec(cx, v.value, t, spec)
