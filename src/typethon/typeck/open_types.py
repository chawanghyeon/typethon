import ast
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import replace
from typing import NoReturn

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only, span_of, written_after
from typethon.middle.contracts import nameable, type_fix
from typethon.middle.program import INIT, Var
from typethon.middle.types import (
    FLOAT,
    INT,
    JSON_VALUE,
    JSONV,
    NONE,
    STR,
    ClassT,
    DictT,
    ListT,
    Mode,
    OptT,
    SetT,
    Type,
    UnionT,
    VarTupleT,
    dict_type,
    json_shaped,
    plain,
    set_type,
    show,
    stored,
    union_of,
)
from typethon.syntax.astutil import order_of, source_text, stands_for
from typethon.syntax.calls import empty_table, method_call
from typethon.syntax.expressions import is_none
from typethon.syntax.walk import own_nodes
from typethon.typeck.arguments import typed_arguments
from typethon.typeck.choices import Again
from typethon.typeck.lineage import class_type
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import check_name
from typethon.validate.class_shape import constant

UNPLACED = ast.Pass(lineno=0, col_offset=0, end_lineno=0, end_col_offset=0)
PARTIALS: dict[type[ast.expr], tuple[type, str, str]] = {
    ast.List: (ListT, "append to it", "list[int] = []"),
    ast.Dict: (DictT, "set a key", "dict[str, int] = {}"),
    ast.Call: (SetT, "add to it", "set[int] = set()"),
}


def loosened(cx: FnCtxt, e: ast.expr) -> bool:
    return span_of(e) in cx.choices.loose - cx.choices.strict


def loosen(cx: FnCtxt, e: ast.expr) -> None:
    made, span = cx.choices, span_of(e)
    if JSON_VALUE not in cx.classes or span in made.strict:
        return
    (made.strict if span in made.loose else made.loose).add(span)
    raise Again()


def partial_hint(cx: FnCtxt, target: ast.Name, literal: ast.expr, first: bool) -> str:
    _, how, example = PARTIALS[type(literal)]
    declared, equals, value = example.partition(" = ")
    owner, _, attribute = cx.errors.shown.get(target.id, "").rpartition(".")
    written = f"{attribute}: ClassVar[{declared}]{equals}{value}" if owner else f"{target.id}: {example}"
    return f"{how}{' first' if first else ''} or annotate it like `{written}`"


def needs_optional(literal: ast.expr) -> CompileError:
    return error_at(literal, Code.OPTIONAL_VALUE, "`None` needs a `T | None` type here")


def starts_partial(cx: FnCtxt, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> bool:
    if var is not None or annot is not None or not empty_table(value) or cx.bindings.key(target) in cx.partial:
        return False
    if isinstance(value, ast.List | ast.Dict) and loosened(cx, value):
        return False
    check_name(cx, target.id, target)
    cx.partial[cx.bindings.key(target)] = (target, value)
    return True


def started_as_json(cx: FnCtxt, name: str, literal: ast.expr) -> Fix | None:
    written = {ast.List: ListT(JSONV), ast.Dict: DictT(STR, JSONV)}.get(type(literal))
    if written is None:
        return None
    return type_fix(cx.errors, written_after(cx.partial[name][0], f": {show(written)}"), "the type where it is made")


def fill_by_assignment(cx: FnCtxt, target: ast.Name, value: ast.expr) -> None:
    name = cx.bindings.key(target)
    literal = cx.partial[name][1]
    t = stored_value(cx, value, None)
    if not isinstance(t, PARTIALS[type(literal)][0]):
        raise error_at(
            value,
            Code.INVALID_ASSIGNMENT,
            f"`{target.id}` started as `{source_text(literal)}`, so it cannot hold {show(t)}",
            started_as_json(cx, name, literal) if t == JSONV else None,
        )
    fill(cx, name, t)
    cx.types[target] = t


def unfilled(cx: FnCtxt) -> None:
    for literal in cx.nones.values():
        raise needs_optional(literal)
    for name, (target, literal) in cx.partial.items():
        if cx.current().name != INIT or name not in cx.module.values:
            raise uninferred(cx, target, literal)
        cx.current().waiting[name] = (target, literal)


def none_type(cx: FnCtxt, target: ast.Name) -> Type | None:
    name = cx.bindings.key(target)
    found = dict.fromkeys(cx.given_values.get(name, []))
    known = [t for t in found if t is not None]
    t = holder(cx, known) if len(known) == len(found) else None
    return t if t is not None and nameable(t) and name not in cx.module.shared.values() else None


def takes_type(cx: FnCtxt, target: ast.Name) -> bool:
    built = cx.module.values.get(cx.bindings.key(target))
    written = None if built is None else stands_for(built)
    return isinstance(written, ast.Assign) and constant(written) is not None


def untyped_none(cx: FnCtxt, target: ast.Name) -> CompileError:
    message = f"`{target.id}` starts as None, so its type must say what else it holds"
    t = none_type(cx, target)
    if t is None or not takes_type(cx, target):
        fix = help_only("write the type of that value before `| None`, as `current: int | None = None`")
    else:
        text = cx.errors.show(show(t if isinstance(t, OptT) else OptT(t)))
        fix = type_fix(cx.errors, written_after(target, f": {text}"), "the type of what it holds")
    return error_at(target, Code.MISSING_ANNOTATION, message, fix)


def uninferred(cx: FnCtxt, target: ast.Name, literal: ast.expr) -> CompileError:
    if is_none(literal):
        return untyped_none(cx, target)
    message = f"cannot infer the type of `{target.id}`; {partial_hint(cx, target, literal, False)}"
    return error_at(target, Code.MISSING_ANNOTATION, message, table_fix(cx, target))


def alternatives(t: Type) -> list[Type]:
    if isinstance(t, OptT):
        return [*alternatives(t.inner), NONE]
    return [*t.declared()] if isinstance(t, UnionT) else [plain(t)]


def holder(cx: FnCtxt, held: Iterable[Type]) -> Type | None:
    found = dict.fromkeys(part for t in held for part in alternatives(t))
    members = [t for t in found if t != NONE]
    if JSONV in members:
        members = [t for t in members if t == JSONV] if all(json_shaped(t, ()) for t in members) else []
    bases = {name: c.base for name, c in cx.classes.items() if c.base is not None}
    if not members or not all(map(nameable, members)) or {INT, FLOAT} <= {*members}:
        return None
    try:
        joined = members[0] if len(members) == 1 else union_of(members, UNPLACED, bases)
    except CompileError:
        return None
    return OptT(joined) if NONE in found else joined


def table_holder(cx: FnCtxt, found: Iterable[Type]) -> Type | None:
    tables = list(found)
    kinds = {type(t) for t in tables}
    if kinds == {ListT} or kinds == {SetT}:
        item = holder(cx, [t.elem for t in tables if isinstance(t, ListT | SetT)])
        return None if item is None else replace(tables[0], elem=item)
    if kinds != {DictT}:
        return None
    keys, values = (holder(cx, [getattr(t, part) for t in tables]) for part in ("key", "value"))
    return None if keys is None or values is None else DictT(keys, values)


def several(cx: FnCtxt, held: Iterable[Type], how: str) -> Fix:
    shown = sorted(f"`{cx.errors.show(show(t))}`" for t in held)
    many = "both" if len(shown) == 2 else "all of them"
    return help_only(f"{how} {' and '.join(shown)}; write the type that takes {many}")


def table_fix(cx: FnCtxt, target: ast.Name) -> Fix | None:
    found = dict.fromkeys(cx.tables.get(cx.bindings.key(target), []))
    if not found or not takes_type(cx, target):
        return None
    t = table_holder(cx, found)
    if t is None:
        return several(cx, found, "it is given")
    text = cx.errors.show(show(t))
    return type_fix(cx.errors, written_after(target, f": {text}"), "the type of what it holds")


def learn_table(cx: FnCtxt, name: str, t: Type) -> NoReturn:
    cx.tables.setdefault(name, []).append(t)
    raise CompileError()


def awaiting(cx: FnCtxt, e: ast.Name, name: str) -> tuple[ast.Name, ast.expr] | None:
    init, func = cx.funcs.get(INIT), cx.current()
    if init is None or func is init or name not in init.waiting:
        return None
    return init.waiting[name] if any(n.id == name for n in cx.free.get(func.node, [])) else None


def asked_early(cx: FnCtxt, e: ast.expr) -> bool:
    if not isinstance(e, ast.Name) or cx.bindings.key(e) not in cx.partial:
        return False
    cx.early.setdefault(cx.bindings.key(e), e)
    return True


def used_early(cx: FnCtxt, name: str, t: Type | None) -> None:
    e, (target, literal) = cx.early.pop(name), cx.partial[name]
    assigned = [n.targets for n in own_nodes(cx.current().node) if isinstance(n, ast.Assign)]
    if t is not None and cx.current().name != INIT and name not in cx.choices.tables:
        cx.choices.tables[name] = t
        raise Again()
    message, fix = f"`{e.id}` is used before its item type is known", None
    if t is None or [target] not in assigned:
        message = f"{message}; {partial_hint(cx, target, literal, True)}"
    else:
        text = cx.errors.show(show(t))
        fix = type_fix(cx.errors, written_after(target, f": {text}"), "the type of what it holds")
    with cx.errors.within(cx.current().node):
        raise error_at(e, Code.MISSING_ANNOTATION, message, fix)


POURS = {"extend": ast.List, "update": ast.Dict}


def poured_into(cx: FnCtxt, n: ast.AST, name: str) -> ast.expr | None:
    call = method_call(n) if isinstance(n, ast.Call) else None
    if isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Add):
        holder, value, kind = n.target, n.value, ast.List
    elif call is not None and call[1].attr in POURS and len(call[0].args) == 1 and not call[0].keywords:
        holder, value, kind = call[1].value, call[0].args[0], POURS[call[1].attr]
    else:
        return None
    return value if partial_kind(cx, holder, kind) == name else None


def first_given(cx: FnCtxt, n: ast.AST, name: str) -> Type | None:
    poured = poured_into(cx, n, name)
    if poured is not None:
        held = cx.enter.expr(cx, poured, None, Mode.READ)
        return held if isinstance(held, ListT | DictT) and not isinstance(held, VarTupleT) else None
    return first_entry(cx, n, name) if isinstance(n, ast.Assign) else first_item(cx, n, name)


def first_entry(cx: FnCtxt, n: ast.Assign, name: str) -> Type | None:
    target = n.targets[0]
    if len(n.targets) != 1 or not isinstance(target, ast.Subscript):
        return None
    if partial_kind(cx, target.value, ast.Dict) != name:
        return None
    return dict_type(cx.enter.expr(cx, target.slice, None, Mode.READ), item_value(cx, n.value, None), target.slice)


def first_item(cx: FnCtxt, n: ast.AST, name: str) -> Type | None:
    call = method_call(n) if isinstance(n, ast.Call) else None
    if call is None or len(call[0].args) != 1:
        return None
    (item,), changed = call[0].args, call[1]
    if changed.attr == "append" and partial_kind(cx, changed.value, ast.List) == name:
        return ListT(item_value(cx, item, None))
    if changed.attr == "add" and partial_kind(cx, changed.value, ast.Call) == name:
        return set_type(item_value(cx, item, None), item)
    return None


def look_ahead(cx: FnCtxt, name: str) -> None:
    given = [n for n in own_nodes(cx.current().node) if isinstance(n, ast.Assign | ast.AugAssign | ast.Call)]
    lost, cx.poisoned = cx.poisoned, set()
    for n in sorted(given, key=order_of):
        with suppress(CompileError):
            t = first_given(cx, n, name)
            if t is not None and not any(isinstance(part, OptT | UnionT) for part in vars(t).values()):
                used_early(cx, name, t)
    cx.poisoned = lost


def report_early(cx: FnCtxt) -> None:
    for name in list(cx.early):
        look_ahead(cx, name)
        used_early(cx, name, None)


def fill(cx: FnCtxt, name: str, t: Type) -> None:
    if name not in cx.partial:
        learn_table(cx, name, t)
    if name in cx.early:
        used_early(cx, name, t)
    target, literal = cx.partial.pop(name)
    cx.define_local(name, t, target.id)
    cx.types[target] = t
    cx.types[literal] = t
    if isinstance(literal, ast.Dict):
        cx.displays[name] = literal
    if isinstance(t, SetT) and isinstance(literal, ast.Call):
        cx.calls[literal] = t


def fill_expected(cx: FnCtxt, e: ast.Name, expected: Type) -> None:
    name = cx.bindings.key(e)
    if name in cx.partial and isinstance(expected, PARTIALS[type(cx.partial[name][1])][0]):
        cx.early.setdefault(name, e)
        fill(cx, name, expected)
        raise CompileError()


def fill_list(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str) -> Type:
    (item,) = typed_arguments(cx, e, [(None, Mode.OWN)], "`append`")
    fill(cx, name, ListT(as_item(cx, e.args[0], stored(item, e.args[0]))))
    cx.enter.expr(cx, f.value, None, Mode.INOUT)
    return NONE


def stored_value(cx: FnCtxt, value: ast.expr, expected: Type | None) -> Type:
    return stored(cx.enter.expr(cx, value, expected, Mode.OWN), value)


def item_value(cx: FnCtxt, value: ast.expr, expected: Type | None) -> Type:
    t = stored_value(cx, value, expected)
    return as_item(cx, value, t) if expected is None else t


def as_item(cx: FnCtxt, value: ast.expr, t: Type) -> Type:
    held = class_type(cx, t.name) if isinstance(t, ClassT) else t
    return t if held == t else stored_value(cx, value, held)


def fill_dict(cx: FnCtxt, target: ast.Subscript, name: str, value: ast.expr) -> None:
    key = cx.enter.expr(cx, target.slice, None, Mode.READ)
    item = item_value(cx, value, None)
    t = dict_type(key, item, target.slice)
    fill(cx, name, t)
    cx.types[target.value] = t
    cx.types[target] = item


def partial_kind(cx: FnCtxt, e: ast.expr, kind: type[ast.expr]) -> str | None:
    if not isinstance(e, ast.Name):
        return None
    name = cx.bindings.key(e)
    pending = cx.partial.get(name) or awaiting(cx, e, name)
    return name if pending is not None and isinstance(pending[1], kind) else None
