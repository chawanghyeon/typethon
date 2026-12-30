import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, InternalError
from typethon.middle.json_keys import json_key, json_written_as
from typethon.middle.program import DerivedFn
from typethon.middle.types import (
    BYTES,
    FROM_ANY,
    JSON_VALUE,
    JSONV,
    LOOSEN_ANY,
    NONE,
    STR,
    TO_ANY,
    ClassT,
    CoroT,
    DictT,
    EnumT,
    IterT,
    ListT,
    Mode,
    OpaqueT,
    OptT,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    alike_parts,
    json_native,
    json_shaped,
    members_of,
    plain,
    present,
)
from typethon.syntax.calls import starred
from typethon.syntax.expressions import display_items, string_literal
from typethon.typeck.distinct import distinct_of
from typethon.typeck.lineage import record_names
from typethon.typeck.open_types import loosen, loosened
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import require_settled

MIXED = (Code.MISMATCHED_TYPES, Code.OPTIONAL_VALUE, Code.MISSING_ANNOTATION)
JSON_DISPLAYS: dict[type, Type] = {ast.Dict: DictT(STR, JSONV), ast.List: ListT(JSONV)}


def result_of(cx: FnCtxt, name: str, at: ast.expr) -> Type:
    func = cx.funcs.get(name)
    if func is None:
        raise InternalError(f"the compiler named `{name}`, which is no function")
    require_settled(cx, func, at)
    if isinstance(func.ret, IterT):
        return func.ret.item
    return func.ret.result if isinstance(func.ret, CoroT) else func.ret


def freeze(cx: FnCtxt, e: ast.expr) -> None:
    cx.only_read.add(e)
    if isinstance(e, ast.IfExp):
        freeze(cx, e.body)
        freeze(cx, e.orelse)


def json_objects(cx: FnCtxt, t: Type) -> bool:
    return JSON_VALUE in cx.classes and json_shaped(t, record_names(cx))


def kept_alone(cx: FnCtxt, t: Type) -> bool:
    if isinstance(t, EnumT):
        enum = cx.enums[t.name]
        return not (enum.mixin or enum.prints_value)
    if isinstance(t, ClassT):
        return t != JSONV and not cx.classes[t.name].typed and not t.name.startswith("_")
    return t == BYTES or isinstance(t, SetT | OpaqueT) or distinct_of(cx, t) is not None


def rows_with_objects(cx: FnCtxt, e: ast.expr) -> bool:
    rows = [row for row in display_items(e) if isinstance(row, ast.Tuple)]
    return any(t is not None and kept_alone(cx, t) for row in rows for t in map(cx.types.get, row.elts))


def mixed_display(cx: FnCtxt, e: ast.expr, infer: Callable[[Type | None], Type]) -> Type:
    loose = loosened(cx, e)
    try:
        return infer(JSON_DISPLAYS[type(e)] if loose else None)
    except CompileError as error:
        if loose or (any(d.code in MIXED for d in error.diagnostics) and not rows_with_objects(cx, e)):
            loosen(cx, e)
        raise


def json_hint(cx: FnCtxt, e: ast.expr, expected: Type | None) -> Type | None:
    if present(expected) != JSONV:
        return expected
    if isinstance(e, ast.Tuple):
        return TupleT((JSONV,) * len(e.elts)) if e.elts and not starred(e.elts) else VarTupleT(JSONV)
    if isinstance(e, ast.Dict) and e.keys and e.keys[0] is not None and not isinstance(e.keys[0], ast.JoinedStr):
        return DictT(display_key(cx, e.keys[0]), JSONV)
    return JSON_DISPLAYS.get(type(e), expected)


def display_key(cx: FnCtxt, key: ast.expr) -> Type:
    if string_literal(key) is not None:
        return STR
    t = cx.enter.expr(cx, cx.bindings.copied(key), None, Mode.READ)
    return plain(t) if json_key(t) else STR


def forget_conversion(cx: FnCtxt, e: ast.expr) -> None:
    if cx.widened.pop(e, None) is not None:
        cx.json_calls.pop(e, None)
        cx.value_reads.pop(e, None)


def json_conversion(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
    if expected is None or use is Mode.INOUT or JSON_VALUE not in cx.classes:
        return None
    if t == expected or (t == JSONV and present(expected) == JSONV):
        return None
    cx.widened[e] = t
    if present(expected) == JSONV:
        return json_written(cx, e, t, expected)
    if t == JSONV and e not in cx.hinted and json_shaped(expected, record_names(cx)):
        return any_conversion(cx, e, FROM_ANY, expected)
    return any_conversion(cx, e, LOOSEN_ANY, expected) if holds_as_any(t, expected) else None


def holds_as_any(t: Type, expected: Type) -> bool:
    slot, given = present(expected), present(t)
    if slot is None or given is None or given in members_of(slot) or (given != t and slot == expected):
        return False
    return json_native(t) and any(isinstance(m, ListT | DictT) and loosens(given, m) for m in members_of(slot))


def loosens(t: Type, want: Type) -> bool:
    if want == JSONV or t == want:
        return True
    held = alike_parts(t, want) if isinstance(t, ListT | DictT | OptT | TupleT) else None
    return held is not None and all(loosens(a, b) for a, b in held)


def json_written(cx: FnCtxt, e: ast.expr, t: Type, expected: Type) -> Type | None:
    nothing = t == NONE and isinstance(e, ast.Constant) and expected == JSONV
    records = {name for name, c in cx.classes.items() if c.dataclass}
    if not (nothing or json_written_as(t, records)):
        return None
    return any_conversion(cx, e, TO_ANY, expected)


def any_conversion(cx: FnCtxt, e: ast.expr, conversion: str, target: Type) -> Type:
    runs = cx.libraries.derived[conversion].runs
    cx.json_calls[e], cx.value_reads[e] = DerivedFn(conversion, runs=runs), target
    return target
