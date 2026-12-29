import ast
from contextlib import suppress

from typethon.diagnostics.errors import CompileError, Span, span_of
from typethon.middle.function_names import FIELD_LOCAL
from typethon.middle.types import (
    BOOL,
    NONE,
    PRIMS,
    ClassT,
    ListT,
    LitT,
    Mode,
    Type,
    dict_type,
    set_type,
)
from typethon.syntax.calls import empty_table
from typethon.syntax.expressions import is_none
from typethon.typeck.lineage import PENDING, lineage, written_class
from typethon.typeck.open_types import PARTIALS, poured_item, poured_type, stored_value, type_with_gaps
from typethon.typeck.places import variable_place
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_reads import key_shown


def field_start(cx: FnCtxt, cls: str, field: str) -> Span:
    declared = [cx.lowered.untyped.get(cx.classes[name].node.name, {}) for name in lineage(cx, cls)]
    return span_of(next(fields[field].at for fields in declared if field in fields))


def inherited_field(cx: FnCtxt, e: ast.expr) -> tuple[str, str] | None:
    if not isinstance(e, ast.Name) or not e.id.startswith(FIELD_LOCAL):
        return None
    held, owner = cx.current().vars.get(cx.bindings.key(e)), cx.current().owner
    return None if held is None or held.type != PENDING or owner is None else (owner, e.id.removeprefix(FIELD_LOCAL))


def opened(cx: FnCtxt, cls: str, field: str, value: ast.expr) -> bool:
    if inherited_field(cx, value) is not None:
        cx.classes[cls].fields[field] = PENDING
        return True
    if not isinstance(value, ast.Name) or field not in cx.lowered.untyped.get(cx.classes[cls].node.name, {}):
        return False
    key = cx.bindings.key(value)
    if cx.classes[cls].fields.get(field) == PENDING:
        return True
    if key in cx.partial:
        cx.early.pop(key, None)
        cx.started[field_start(cx, cls, field)] = cx.partial.pop(key)[1]
    elif key in cx.nones and cx.current().vars[key].type == NONE:
        cx.nones.pop(key)
        learn(cx, cls, field, NONE)
    else:
        return False
    cx.classes[cls].fields[field] = PENDING
    return True


def learn(cx: FnCtxt, cls: str, field: str, t: Type) -> None:
    if written_class(cx, cls):
        where = field_start(cx, cls, field)
        if where not in cx.started or t == NONE or isinstance(t, PARTIALS[type(cx.started[where])][0]):
            cx.passed_types.setdefault(where, []).append(PRIMS[t.name] if isinstance(t, LitT) else t)


def pending_field(cx: FnCtxt, e: ast.expr) -> tuple[str, str] | None:
    if isinstance(e, ast.Name):
        return inherited_field(cx, e)
    if not isinstance(e, ast.Attribute) or not any(PENDING in c.fields.values() for c in cx.classes.values()):
        return None
    base = variable_place(cx, e.value)
    if not isinstance(base, ClassT) or cx.classes[base.name].fields.get(e.attr) != PENDING:
        return None
    return base.name, e.attr


def learn_expected(cx: FnCtxt, e: ast.expr, expected: Type | None) -> None:
    field = None if expected is None or expected == BOOL else pending_field(cx, e)
    if field is not None and expected is not None:
        learn(cx, *field, expected)
        raise CompileError()


def learn_store(cx: FnCtxt, target: ast.expr, value: ast.expr) -> None:
    keyed = isinstance(target, ast.Subscript) and not isinstance(target.slice, ast.Slice)
    field = pending_field(cx, target.value if keyed else target)
    if field is None:
        return
    with suppress(CompileError):
        if keyed:
            key = key_shown(cx, target.slice, cx.enter.expr(cx, target.slice, None, Mode.READ))
            held = type_with_gaps(cx, value) or stored_value(cx, value, None)
            learn(cx, *field, dict_type(key, held, value))
        elif is_none(value):
            learn(cx, *field, NONE)
        elif not empty_table(value):
            learn(cx, *field, stored_value(cx, value, None))
    raise CompileError()


def learn_joined(cx: FnCtxt, target: ast.expr, value: ast.expr, name: str) -> None:
    field = pending_field(cx, target)
    if field is None:
        return
    with suppress(CompileError):
        t = type_with_gaps(cx, value) or poured_type(cx, value)
        item = poured_item(t)
        if item is not None:
            t = ListT(item) if name == "extend" else set_type(item, value)
        learn(cx, *field, t)
    raise CompileError()


def learn_added(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> None:
    if len(e.args) != 1:
        return
    if f.attr in ("extend", "update"):
        learn_joined(cx, f.value, e.args[0], f.attr)
    field = pending_field(cx, f.value)
    if field is None:
        return
    with suppress(CompileError):
        t = type_with_gaps(cx, e.args[0]) or stored_value(cx, e.args[0], None)
        if f.attr == "append":
            learn(cx, *field, ListT(t))
        elif f.attr == "add":
            learn(cx, *field, set_type(key_shown(cx, e.args[0], t), e))
    raise CompileError()
