import ast
from collections.abc import Iterable
from dataclasses import replace
from typing import NoReturn

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced, span_of
from typethon.middle.contracts import missing_type, storable, typed_target
from typethon.middle.function_names import INIT
from typethon.middle.program import Func, Var
from typethon.middle.types import (
    FLOAT,
    INT,
    JSON_VALUE,
    JSONV,
    LOST,
    NONE,
    STR,
    ClassT,
    DictT,
    IterT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    dict_type,
    json_shaped,
    or_none,
    plain,
    present,
    show,
    stored,
    union_of,
)
from typethon.syntax.astutil import source_text, stands_for
from typethon.syntax.calls import empty_table, method_call
from typethon.syntax.comprehensions import items_written
from typethon.syntax.expressions import is_none, leaves, named
from typethon.syntax.loose_types import loose_annotation
from typethon.syntax.names import identifiers, loaded_names
from typethon.syntax.statements import assigned_value, only_returned
from typethon.syntax.walk import own_nodes
from typethon.typeck.arguments import typed_arguments
from typethon.typeck.choices import Again
from typethon.typeck.lineage import class_type, extending, lineage
from typethon.typeck.mixed_displays import as_any
from typethon.typeck.param_evidence import Evidence, literal_type
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_reads import require_key
from typethon.typeck.variables import check_name
from typethon.validate.class_shape import constant

UNPLACED = ast.Pass(lineno=0, col_offset=0, end_lineno=0, end_col_offset=0)
PARTIALS: dict[type[ast.expr], tuple[type, str, str]] = {
    ast.List: (ListT, "append to it", "list[int] = []"),
    ast.Dict: (DictT, "set a key", "dict[str, int] = {}"),
    ast.Call: (SetT, "add to it", "set[int] = set()"),
}
STARTS: dict[type[ast.expr], tuple[str, frozenset[str]]] = {
    ast.List: ("[]", frozenset(("append", "extend", "insert", "reverse", "sort"))),
    ast.Dict: ("{}", frozenset(("get", "items", "keys", "popitem", "setdefault", "values"))),
    ast.Call: ("set()", frozenset(("add", "discard"))),
}


def poured_type(cx: FnCtxt, e: ast.expr) -> Type:
    return cx.enter.expr(cx, items_written(e), None, Mode.READ)


def poured_item(t: Type | None) -> Type | None:
    return t.item if type(t) is IterT else t.elem if isinstance(t, ListT | SetT) else None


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


def methods_called(cx: FnCtxt, func: Func, name: str) -> dict[str, ast.Attribute]:
    called = [n.func for n in own_nodes(func.node) if isinstance(n, ast.Call)]
    held = [f for f in called if isinstance(f, ast.Attribute)]
    return {f.attr: f for f in held if isinstance(f.value, ast.Name) and cx.bindings.key(f.value) == name}


def started_apart(cx: FnCtxt, func: Func, target: ast.Name, literal: ast.expr) -> CompileError | None:
    asked, written = methods_called(cx, func, cx.bindings.key(target)), STARTS[type(literal)][0]
    shown = {start: names for start, methods in STARTS.values() if (names := sorted(asked.keys() & methods))}
    if len(shown) != 1 or written in shown:
        return None
    ((start, names),) = shown.items()
    message = f"`{target.id}` starts as `{written}`, which has no method `{names[0]}`"
    edits = (replaced(literal, start),) if loose_annotation(target) is None else ()
    fix = Fix(f"start it as `{start}`", Applicability.UNSAFE if edits else Applicability.DISPLAY, edits)
    return error_at(asked[names[0]], Code.UNRESOLVED_ATTRIBUTE, message, fix)


def needs_optional(literal: ast.expr, fix: Fix | None = None) -> CompileError:
    return error_at(literal, Code.OPTIONAL_VALUE, "`None` needs a `T | None` type here", fix)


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
    return typed_target(cx.errors, cx.partial[name][0], written, "the type where it is made")


def fill_by_assignment(cx: FnCtxt, target: ast.Name, value: ast.expr) -> None:
    name = cx.bindings.key(target)
    literal = cx.partial[name][1]
    if empty_table(value) and type(value) is type(literal):
        asked_early(cx, target)
        raise CompileError()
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


def report_loose(cx: FnCtxt, func: Func) -> None:
    for target in own_nodes(func.node):
        t = cx.types.get(target) if isinstance(target, ast.Name) and loose_annotation(target) is not None else None
        if isinstance(target, ast.Name) and t is not None and t != LOST:
            with cx.errors.within():
                raise missing_type(target, f"`{target.id}`", "", typed_target(cx.errors, target, t))


def unfilled(cx: FnCtxt) -> None:
    for literal in cx.nones.values():
        raise needs_optional(literal)
    for name, (target, literal) in cx.partial.items():
        if cx.current().name != INIT or name not in cx.module.values:
            raise uninferred(cx, cx.current(), target, literal)
        cx.current().waiting[name] = (target, literal)


def value_behind(cx: FnCtxt, value: ast.expr) -> ast.expr:
    held = cx.module.values.get(value.id) if isinstance(value, ast.Name) else None
    return value if held is None else assigned_value(held) or value


def overriding_values(cx: FnCtxt, name: str) -> list[ast.expr]:
    found = next((held for held, var in cx.module.shared.items() if var == name), None)
    if found is None:
        return []
    owner, attr = found
    getters = [getter for c in extending(cx, owner) if (getter := cx.funcs.get(f"{c}.{attr}")) is not None]
    values = [value for g in getters if (value := only_returned(g.node.body)) is not None]
    return [v for v in values if not named(v, (name,)) and not is_none(value_behind(cx, v))]


def shown_by_reads(cx: FnCtxt, name: str) -> Type | None:
    if name not in cx.module.values:
        return None
    readers = [f for f in cx.funcs.values() if f.node.lineno > 0 and name in loaded_names(f.node)]
    shown = {t for f in readers if (t := Evidence(cx, f).of(name)) is not None and t != JSONV}
    return next(iter(shown)) if len(shown) == 1 else None


def none_type(cx: FnCtxt, target: ast.Name) -> Type | None:
    name = cx.bindings.key(target)
    others = [literal_type(cx, value) for value in overriding_values(cx, name)]
    found = dict.fromkeys([*cx.given_values.get(name, []), *others])
    known = [t for t in found if t is not None]
    t = holder(cx, known) if len(known) == len(found) else None
    t = t if found else shown_by_reads(cx, name)
    return t if t is not None and storable(t) else None


def takes_type(cx: FnCtxt, target: ast.Name) -> bool:
    built = cx.module.values.get(cx.bindings.key(target))
    written = None if built is None else stands_for(built)
    return isinstance(written, ast.Assign) and constant(written) is not None


def quoted_class(cx: FnCtxt, target: ast.Name, t: Type, fix: Fix) -> Fix:
    in_class = cx.bindings.key(target) in cx.module.shared.values()
    if not in_class or not fix.edits or cx.classes.keys().isdisjoint(identifiers(show(t))):
        return fix
    edit = fix.edits[0]
    return replace(fix, edits=(replace(edit, content=f': "{edit.content.removeprefix(": ")}"'),))


def in_dataclass(cx: FnCtxt, target: ast.Name) -> bool:
    name = cx.bindings.key(target)
    return any(var == name and cx.classes[c].dataclass for (c, _), var in cx.module.shared.items() if c in cx.classes)


def untyped_none(cx: FnCtxt, target: ast.Name) -> CompileError:
    message = f"`{target.id}` starts as None, so its type must say what else it holds"
    t = none_type(cx, target)
    if in_dataclass(cx, target):
        fix = help_only(f"write its type, as `{target.id}: ClassVar[int | None] = None`")
    elif t is None or not takes_type(cx, target):
        fix = help_only(f"write the type of that value before `| None`, as `{target.id}: int | None = None`")
    else:
        found = typed_target(cx.errors, target, t if isinstance(t, OptT) else OptT(t))
        fix = quoted_class(cx, target, t, found)
    return error_at(target, Code.MISSING_ANNOTATION, message, fix)


def uninferred(cx: FnCtxt, func: Func, target: ast.Name, literal: ast.expr) -> CompileError:
    if is_none(literal):
        return untyped_none(cx, target)
    apart = started_apart(cx, func, target, literal)
    if apart is not None:
        return apart
    message = f"cannot infer the type of `{target.id}`; {partial_hint(cx, target, literal, False)}"
    return error_at(target, Code.MISSING_ANNOTATION, message, table_fix(cx, target))


def alternatives(t: Type) -> list[Type]:
    if isinstance(t, OptT):
        return [*alternatives(t.inner), NONE]
    return [*t.declared()] if isinstance(t, UnionT) else [plain(t)]


def with_gaps(cx: FnCtxt, rows: list[Type]) -> list[Type]:
    tuples = [t for t in rows if isinstance(t, TupleT)]
    gaps = any(part == NONE for t in tuples for part in t.elems)
    if not gaps or len(tuples) != len(rows) or len({len(t.elems) for t in tuples}) != 1:
        return rows
    columns = [holder(cx, column) for column in zip(*(t.elems for t in tuples), strict=True)]
    known = [t for t in columns if t is not None]
    return [TupleT(tuple(known))] if len(known) == len(columns) else []


def holder(cx: FnCtxt, held: Iterable[Type]) -> Type | None:
    found = dict.fromkeys(part for t in held for part in alternatives(t))
    members = with_gaps(cx, [t for t in found if t != NONE])
    if JSONV in members:
        members = [t for t in members if t == JSONV] if all(json_shaped(t, ()) for t in members) else []
    bases = {name: c.base for name, c in cx.classes.items() if c.base is not None}
    if not members or not all(map(storable, members)) or {INT, FLOAT} <= {*members}:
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
    return typed_target(cx.errors, target, t)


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


def table_added(n: ast.AST) -> tuple[ast.expr, ast.expr] | None:
    if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Subscript):
        return n.targets[0].value, n.value
    call = method_call(n) if isinstance(n, ast.Call) else None
    if call is None or call[1].attr not in ("append", "add") or len(call[0].args) != 1:
        return None
    return call[1].value, call[0].args[0]


def values_added(cx: FnCtxt, name: str) -> list[ast.expr]:
    added = [found for n in own_nodes(cx.current().node) if (found := table_added(n)) is not None]
    mine = [value for table, value in added if isinstance(table, ast.Name) and cx.bindings.key(table) == name]
    return [part for value in mine for part in leaves(value)]


def gaps_of(value: ast.expr) -> list[ast.expr]:
    return [part for part in value.elts if is_none(part)] if isinstance(value, ast.Tuple) else []


def with_gap(t: Type, values: list[ast.expr]) -> Type:
    if not isinstance(t, TupleT):
        return t
    rows = [value.elts for value in values if isinstance(value, ast.Tuple) and len(value.elts) == len(t.elems)]
    lacks = [any(map(is_none, column)) for column in zip(*rows, strict=True)] or [False] * len(t.elems)
    return TupleT(tuple(or_none(part) if lack else part for part, lack in zip(t.elems, lacks, strict=True)))


def with_nones(cx: FnCtxt, name: str, t: Type) -> Type:
    values = values_added(cx, name)
    if isinstance(t, ListT | SetT):
        return replace(t, elem=with_gap(t.elem, values))
    if not isinstance(t, DictT):
        return t
    value = with_gap(t.value, values)
    return replace(t, value=or_none(value) if any(map(is_none, values)) else value)


def later_told(cx: FnCtxt, table: ast.expr, name: str, value: ast.expr) -> None:
    if name in cx.partial and gaps_of(value):
        asked_early(cx, table)
        raise CompileError()


def type_with_gaps(cx: FnCtxt, value: ast.expr) -> Type | None:
    if not isinstance(value, ast.Tuple) or not gaps_of(value):
        return None
    return TupleT(tuple(NONE if is_none(part) else item_value(cx, part, None) for part in value.elts))


def used_early(cx: FnCtxt, name: str, t: Type | None) -> None:
    e, (target, literal) = cx.early.pop(name), cx.partial[name]
    gaps = [part for value in values_added(cx, name) for part in gaps_of(value)] if t is None else []
    if gaps:
        cx.partial.pop(name)
        with cx.errors.within(cx.current().node):
            raise needs_optional(gaps[0], as_any(cx, gaps[0]))
        return
    assigned = [n.targets for n in own_nodes(cx.current().node) if isinstance(n, ast.Assign)]
    if t is not None and cx.current().name != INIT and name not in cx.choices.tables:
        cx.choices.tables[name] = t
        raise Again()
    message, fix = f"`{e.id}` is used before its item type is known", None
    if t is None or [target] not in assigned:
        message = f"{message}; {partial_hint(cx, target, literal, True)}"
    else:
        fix = typed_target(cx.errors, target, t)
    with cx.errors.within(cx.current().node):
        apart = started_apart(cx, cx.current(), target, literal) if t is None else None
        raise apart or error_at(e, Code.MISSING_ANNOTATION, message, fix)


def fill(cx: FnCtxt, name: str, t: Type) -> None:
    if name not in cx.partial:
        learn_table(cx, name, t)
    if name in cx.early:
        used_early(cx, name, with_nones(cx, name, t))
    target, literal = cx.partial.pop(name)
    cx.define_local(name, t, target.id)
    cx.types[target] = t
    cx.types[literal] = t
    if isinstance(literal, ast.Dict):
        cx.displays[name] = literal
    if isinstance(t, SetT) and isinstance(literal, ast.Call):
        cx.calls[literal] = t


def fill_expected(cx: FnCtxt, e: ast.Name, expected: Type) -> None:
    name, expected = cx.bindings.key(e), present(expected) or expected
    if name in cx.partial and isinstance(expected, PARTIALS[type(cx.partial[name][1])][0]):
        cx.early.setdefault(name, e)
        fill(cx, name, expected)
        raise CompileError()


def learn_gaps(cx: FnCtxt, name: str, value: ast.expr, kind: type[ListT] | type[SetT]) -> None:
    t = type_with_gaps(cx, value) if name not in cx.partial else None
    if t is not None:
        learn_table(cx, name, kind(t))


def filled_out(cx: FnCtxt, name: str, t: Type, value: ast.expr) -> Type:
    wide = with_gap(t, values_added(cx, name)) if name in cx.partial and name not in cx.early else t
    return t if wide == t else stored_value(cx, value, wide)


def fill_list(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str) -> Type:
    if len(e.args) == 1:
        later_told(cx, f.value, name, e.args[0])
        learn_gaps(cx, name, e.args[0], ListT)
    (item,) = typed_arguments(cx, e, [(None, Mode.OWN)], "`append`")
    held = as_item(cx, e.args[0], stored(item, e.args[0]))
    fill(cx, name, ListT(filled_out(cx, name, held, e.args[0])))
    cx.enter.expr(cx, f.value, None, Mode.INOUT)
    return NONE


def stored_value(cx: FnCtxt, value: ast.expr, expected: Type | None) -> Type:
    return stored(cx.enter.expr(cx, value, expected, Mode.OWN), value)


def item_value(cx: FnCtxt, value: ast.expr, expected: Type | None) -> Type:
    t = stored_value(cx, value, expected)
    return as_item(cx, value, t) if expected is None else t


def as_item(cx: FnCtxt, value: ast.expr, t: Type) -> Type:
    held = class_type(cx, t.name) if isinstance(t, ClassT) else JSONV if t == OptT(JSONV) else t
    return t if held == t else stored_value(cx, value, held)


def fill_dict(cx: FnCtxt, target: ast.Subscript, name: str, value: ast.expr) -> None:
    key = cx.enter.expr(cx, target.slice, None, Mode.READ)
    if (empty_table(value) or is_none(value)) and asked_early(cx, target.value):
        raise CompileError()
    require_key(cx, target.slice, key)
    later_told(cx, target.value, name, value)
    item = type_with_gaps(cx, value) or item_value(cx, value, None)
    item = filled_out(cx, name, item, value)
    t = dict_type(key, item, target.slice)
    fill(cx, name, t)
    cx.types[target.value] = t
    cx.types[target] = item


def read_through_object(cx: FnCtxt, e: ast.expr) -> str | None:
    if not isinstance(e, ast.Attribute) or not isinstance(e.value, ast.Name) or not cx.module.shared:
        return None
    var = cx.current().vars.get(cx.bindings.key(e.value))
    owners = lineage(cx, var.type.name) if var is not None and isinstance(var.type, ClassT) else []
    return next((name for owner in owners if (name := cx.module.shared.get((owner, e.attr))) is not None), None)


def partial_kind(cx: FnCtxt, e: ast.expr, kind: type[ast.expr]) -> str | None:
    shared, init = read_through_object(cx, e), cx.funcs.get(INIT)
    if shared is not None and init is not None and shared in init.waiting:
        return shared if isinstance(init.waiting[shared][1], kind) else None
    if not isinstance(e, ast.Name):
        return None
    name = cx.bindings.key(e)
    pending = cx.partial.get(name) or awaiting(cx, e, name)
    return name if pending is not None and isinstance(pending[1], kind) else None
