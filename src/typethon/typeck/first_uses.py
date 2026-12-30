import ast
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Span, span_of
from typethon.middle.function_names import INIT
from typethon.middle.types import (
    INT,
    JSONV,
    NONE,
    STR,
    ClassT,
    DictT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    dict_type,
    present,
    set_type,
)
from typethon.syntax.annotation_parts import generic_name
from typethon.syntax.astutil import order_of, placed
from typethon.syntax.calls import empty_table, method_call
from typethon.syntax.contracts import written_contract
from typethon.syntax.expressions import is_none, leaves, named, takes_slice
from typethon.syntax.walk import Transformer, own_nodes, walk
from typethon.typeck.choices import Again
from typethon.typeck.conditions import present_path
from typethon.typeck.filled_fields import own_parts
from typethon.typeck.instances import instance_of, unify_type
from typethon.typeck.lineage import PENDING, field_of_items
from typethon.typeck.narrowing import narrow
from typethon.typeck.open_fields import field_start, learn, pending_field
from typethon.typeck.open_types import PARTIALS, awaiting, item_value, poured_item, poured_type, used_early, with_nones
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_reads import key_shown, require_key
from typethon.typeck.variables import named_place

Place = Callable[[ast.expr], bool]
USES = (ast.Assign, ast.AugAssign, ast.Call, ast.Dict, ast.Subscript)
POURS = {"extend": ListT, "update": DictT}
JOINS: dict[type[ast.operator], type] = {ast.Add: ListT, ast.BitOr: DictT}
OF_JSON: dict[type, Type] = {ListT: ListT(JSONV), DictT: DictT(STR, JSONV)}


def tests_of(test: ast.expr) -> list[ast.expr]:
    return test.values if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And) else [test]


def holds_value(test: ast.expr, name: str) -> bool:
    if isinstance(test, ast.Compare) and isinstance(test.ops[0], ast.IsNot) and is_none(test.comparators[0]):
        test = test.left
    return named(test, (name,))


@dataclass
class Uses:
    cx: FnCtxt
    root: Place
    apart: bool = False
    nodes: list[ast.AST] = field(init=False)
    also: set[str] = field(default_factory=set)
    begun: dict[str, ast.expr] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.nodes = sorted((n for n in own_nodes(self.cx.current().node) if isinstance(n, USES)), key=order_of)

    def names(self, e: ast.expr) -> bool:
        return any(isinstance(n, ast.expr) and (self.root(n) or self.renamed(n)) for n in walk(e))

    def renamed(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Name) and self.cx.bindings.key(e) in self.also | self.begun.keys()

    def begin(self, place: Place) -> None:
        for n in self.nodes:
            call = method_call(n.value) if isinstance(n, ast.Assign) and len(n.targets) == 1 else None
            given = [] if call is None or call[1].attr != "get" or not place(call[1].value) else call[0].args
            if isinstance(n, ast.Assign) and len(given) == 2:
                self.start(n.targets[0], given[1])

    def start(self, target: ast.expr, default: ast.expr) -> None:
        if isinstance(target, ast.Name):
            self.begun[self.cx.bindings.key(target)] = default
        elif isinstance(target, ast.Tuple) and isinstance(default, ast.Tuple):
            for part, value in zip(target.elts, default.elts, strict=False):
                self.start(part, value)

    def tests(self, e: ast.expr) -> bool:
        guards = [n.test for n in own_nodes(self.cx.current().node) if isinstance(n, ast.If)]
        return isinstance(e, ast.Name) and any(named(n, (e.id,)) for test in guards for n in walk(test))

    def guarded(self, e: ast.expr) -> bool:
        ifs = [n for n in own_nodes(self.cx.current().node) if isinstance(n, ast.If)]
        around = [n.test for n in ifs if any(part is e for s in n.body for part in walk(s))]
        return isinstance(e, ast.Name) and any(holds_value(part, e.id) for test in around for part in tests_of(test))

    def twin(self, e: ast.expr) -> ast.expr:
        return self.cx.bindings.copied(e) if self.apart else e

    def told(self, e: ast.expr, typed: Callable[[ast.expr], Type]) -> Type | None:
        with suppress(CompileError):
            return typed(self.twin(e))
        cx, known = self.cx, dict(self.cx.narrowed)
        try:
            for part in walk(e):
                if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Load):
                    name = cx.bindings.copied(part)
                    cx.enter.expr(cx, name, None, Mode.READ)
                    narrow(cx, present_path(cx, name))
            if cx.narrowed != known:
                return typed(self.twin(e))
        except CompileError:
            pass
        finally:
            cx.narrowed = known
        return None

    def read(self, e: ast.expr) -> Type | None:
        return self.told(e, lambda twin: self.cx.enter.expr(self.cx, twin, None, Mode.READ))

    def leaves_open(self, e: ast.expr) -> bool:
        if isinstance(e, ast.Call) and e not in self.cx.unbound and named(e.func, self.cx.generic_classes):
            twin = self.twin(e)
            with suppress(CompileError):
                self.cx.enter.expr(self.cx, twin, None, Mode.READ)
            if isinstance(twin, ast.Call) and twin in self.cx.unbound:
                self.cx.unbound[e] = self.cx.unbound[twin]
        return items_of(self.cx, e) is not None

    def hashed(self, t: Type, e: ast.expr) -> Type:
        return key_shown(self.cx, e, t) if self.apart else t

    def kept(self, e: ast.expr) -> Type | None:
        return self.told(e, lambda twin: item_value(self.cx, twin, None))


class Defaults(Transformer):
    def __init__(self, uses: Uses) -> None:
        self.uses = uses

    def visit_Name(self, node: ast.Name) -> ast.expr:
        begun = self.uses.begun.get(self.uses.cx.bindings.key(node))
        return node if begun is None else self.uses.cx.bindings.copied(begun)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if named(node.func, ("len",)) and self.uses.names(node):
            return placed(ast.Constant(0), node)
        call = method_call(node)
        known = call is not None and call[1].attr == "get" and self.uses.names(call[1].value)
        return node.args[1] if known and len(node.args) == 2 else node

    def visit_IfExp(self, node: ast.IfExp) -> ast.expr:
        self.generic_visit(node)
        apart = [part for part in (node.body, node.orelse) if not self.uses.names(part)]
        return apart[0] if len(apart) == 1 else node


def entry_of(place: Place) -> Place:
    return lambda e: isinstance(e, ast.Subscript) and not isinstance(e.slice, ast.Slice) and place(e.value)


def with_names(uses: Uses, entry: Place) -> Place:
    kept = [n for n in uses.nodes if isinstance(n, ast.Assign) and len(n.targets) == 1 and entry(n.value)]
    names = {uses.cx.bindings.key(t) for n in kept if isinstance(t := n.targets[0], ast.Name)}
    uses.also |= names
    return lambda e: entry(e) or (isinstance(e, ast.Name) and uses.cx.bindings.key(e) in names)


def item_added(uses: Uses, given: ast.expr) -> Type | None:
    if not uses.names(given):
        return uses.kept(given)
    return uses.kept(Defaults(uses).visit(uses.cx.bindings.copied(given)))


def list_or_set(uses: Uses, n: ast.AST, place: Place) -> Type | None:
    call = method_call(n) if isinstance(n, ast.Call) else None
    if call is None or len(call[0].args) != 1 or call[0].keywords or not place(call[1].value):
        return None
    given, name = call[0].args[0], call[1].attr
    if name in POURS:
        return poured(uses, given, POURS[name])
    item = item_added(uses, given) if name in ("append", "add") else None
    if item is None:
        return None
    item = present(item) or item if uses.guarded(given) else item
    return ListT(item) if name == "append" else set_type(uses.hashed(item, given), given)


def poured(uses: Uses, value: ast.expr, kind: type) -> Type | None:
    held = uses.told(value, lambda twin: poured_type(uses.cx, twin))
    if held == JSONV and kind in OF_JSON:
        return OF_JSON[kind]
    if isinstance(held, kind) and not isinstance(held, VarTupleT):
        return held
    items = poured_item(held)
    if kind is ListT:
        return None if items is None else ListT(items)
    return None if items is None or isinstance(items, TupleT) else set_type(items, value)


def handed_beside(uses: Uses, n: ast.AST, place: Place) -> Type | None:
    callee = uses.cx.funcs.get(n.func.id) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) else None
    if callee is None or not isinstance(n, ast.Call) or not n.args or not place(n.args[0]):
        return None
    params = [*callee.node.args.posonlyargs, *callee.node.args.args]
    patterns = [None if a.annotation is None else written_contract(a.annotation)[1] for a in params]
    listed = patterns[0] if patterns else None
    if (
        not isinstance(listed, ast.Subscript)
        or generic_name(listed) != "list"
        or not isinstance(listed.slice, ast.Name)
    ):
        return None
    beside = zip(n.args[1:], patterns[1:], strict=False)
    given = next((a for a, pattern in beside if named(pattern, (listed.slice.id,))), None)
    item = None if given is None or listed.slice.id not in uses.cx.type_vars else item_added(uses, given)
    return None if item is None else ListT(item)


def joined_parts(e: ast.expr) -> list[ast.expr]:
    if isinstance(e, ast.BinOp) and type(e.op) in JOINS:
        return [*joined_parts(e.left), *joined_parts(e.right)]
    return [e]


def part_of(place: Place, e: ast.expr) -> bool:
    return place(e.value if takes_slice(e) else e)


def built_again(uses: Uses, n: ast.AST, place: Place) -> Type | None:
    if not isinstance(n, ast.Assign) or len(n.targets) != 1 or not place(n.targets[0]):
        return None
    if isinstance(n.value, ast.List):
        spread = any(isinstance(e, ast.Starred) and part_of(place, e.value) for e in n.value.elts)
        added = [e for e in n.value.elts if not isinstance(e, ast.Starred)]
        item = uses.kept(added[0]) if spread and added else None
        return None if item is None else ListT(item)
    parts = joined_parts(n.value)
    kept = [part for part in parts if part_of(place, part)]
    others = [part for part in parts if not uses.names(part)]
    if not kept or not others or not isinstance(n.value, ast.BinOp):
        return None
    return poured(uses, others[0], JOINS[type(n.value.op)])


def items_held(uses: Uses, place: Place, kind: type | None) -> Type | None:
    for n in uses.nodes:
        joined = JOINS.get(type(n.op)) if isinstance(n, ast.AugAssign) and place(n.target) else None
        if isinstance(n, ast.AugAssign) and joined is not None:
            found = poured(uses, n.value, joined)
        else:
            found = list_or_set(uses, n, place) or handed_beside(uses, n, place) or built_again(uses, n, place)
        if found is not None and (kind is None or isinstance(found, kind)):
            return found
    return None


def key_of(uses: Uses, entry: Place) -> tuple[Type, ast.expr] | None:
    for n in uses.nodes:
        if isinstance(n, ast.Subscript) and entry(n):
            entered = n in uses.cx.entered and isinstance(n.slice, ast.Tuple)
            key = n.slice.elts[0] if entered and isinstance(n.slice, ast.Tuple) else n.slice
            t = uses.read(key)
            if t is not None:
                return present(t) or t if uses.tests(key) else t, key
    return None


def values_given(uses: Uses, entry: Place) -> Iterator[ast.expr]:
    for n in uses.nodes:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and entry(n.targets[0]):
            yield from leaves(n.value)
        elif isinstance(n, ast.Subscript) and n in uses.cx.entered and entry(n) and isinstance(n.slice, ast.Tuple):
            yield n.slice.elts[1]


def items_of(cx: FnCtxt, made: ast.expr) -> DictT | ListT | SetT | None:
    template = cx.unbound[made][0] if isinstance(made, ast.Call) and made in cx.unbound else ""
    items = cx.libraries.contained.get(cx.errors.shown.get(template, ""))
    pattern = None if items is None else cx.classes[template].fields.get(items)
    return pattern if isinstance(pattern, DictT | ListT | SetT) else None


def inner_items(cx: FnCtxt, t: Type) -> Type | None:
    items = field_of_items(cx, t)
    return cx.classes[t.name].fields.get(items) if items is not None and isinstance(t, ClassT) else None


def unify_items(cx: FnCtxt, pattern: Type, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
    inner = inner_items(cx, pattern)
    pattern = inner if type(inner) is type(got) and inner is not None else pattern
    if isinstance(pattern, DictT) and isinstance(got, DictT):
        unify_type(cx, pattern.key, got.key, bound, at)
        unify_items(cx, pattern.value, got.value, bound, at)
    else:
        unify_type(cx, pattern, got, bound, at)


def object_type(cx: FnCtxt, made: ast.Call, t: Type | None) -> Type | None:
    pattern = items_of(cx, made)
    if t is None or pattern is None:
        return None
    template, bound = cx.unbound[made][0], dict(cx.unbound[made][1])
    params = cx.generic_classes[template]
    with suppress(CompileError):
        unify_items(cx, pattern, t, bound, made)
        if all(p in bound for p in params):
            return instance_of(cx, template, tuple(bound[p] for p in params), made)
    return None


def object_held(uses: Uses, place: Place, made: ast.expr) -> Type | None:
    pattern = items_of(uses.cx, made)
    if pattern is None or not isinstance(made, ast.Call):
        return None
    t = held(uses, place, type(pattern))
    if t is None and isinstance(pattern, DictT) and pattern.value == INT:
        items = held(uses, place, SetT)
        t = DictT(items.elem, INT) if isinstance(items, SetT) else None
    return object_type(uses.cx, made, t)


def value_of(uses: Uses, entry: Place) -> Type | None:
    given = list(values_given(uses, entry))
    made = next((value for value in given if uses.leaves_open(value)), None)
    if made is not None:
        return object_held(uses, with_names(uses, entry), made)
    for value in given:
        t = None if empty_table(value) or uses.names(value) else uses.kept(value)
        if t is not None:
            return t
    kinds = {PARTIALS[type(value)][0] for value in given if empty_table(value)}
    inner = held(uses, with_names(uses, entry), kinds.pop() if len(kinds) == 1 else None)
    if inner is not None or kinds:
        return inner
    later = [Defaults(uses).visit(uses.cx.bindings.copied(value)) for value in given if uses.names(value)]
    changes = [n.value for n in uses.nodes if isinstance(n, ast.AugAssign) and entry(n.target)]
    return next((t for value in [*later, *changes] if (t := uses.kept(value)) is not None), None)


def without_spread(e: ast.Dict, place: Place) -> ast.Dict | None:
    kept = [(k, v) for k, v in zip(e.keys, e.values, strict=True) if k is not None or not place(v)]
    if len(kept) in (0, len(e.keys)):
        return None
    return placed(ast.Dict([k for k, _ in kept], [v for _, v in kept]), e)


def spread_beside(uses: Uses, place: Place) -> Type | None:
    rests = (without_spread(n, place) for n in uses.nodes if isinstance(n, ast.Dict))
    found = (uses.read(rest) for rest in rests if rest is not None)
    return next((t for t in found if isinstance(t, DictT)), None)


def held(uses: Uses, place: Place, kind: type | None) -> Type | None:
    found = None
    with suppress(CompileError):
        found = items_held(uses, place, kind)
    if found is None and kind is ListT:
        inner = held(uses, with_names(uses, entry_of(place)), None)
        found = None if inner is None else ListT(inner)
    if found is None and kind in (DictT, None):
        entry = entry_of(place)
        uses.begin(place)
        key = key_of(uses, entry)
        value = None if key is None else value_of(uses, entry)
        with suppress(CompileError):
            found = None if key is None or value is None else dict_type(uses.hashed(*key), value, key[1])
        found = found or spread_beside(uses, place)
    return found if kind is None or isinstance(found, kind) else None


def look_ahead(cx: FnCtxt, name: str, kind: type) -> Type | None:
    lost, cx.poisoned = cx.poisoned, set()
    place = named_place(cx, name)
    t = held(Uses(cx, place), place, kind)
    cx.poisoned = lost
    if t is None or any(isinstance(part, OptT | UnionT) for part in vars(t).values()):
        return None
    return with_nones(cx, name, t)


def known_key(cx: FnCtxt, name: str) -> None:
    lost, cx.poisoned = cx.poisoned, set()
    place, keys = named_place(cx, name), list[tuple[Type, ast.expr]]()
    while (key := key_of(Uses(cx, place), entry_of(place))) is not None:
        place = entry_of(place)
        keys.append(key)
    cx.poisoned = lost
    for t, e in keys:
        require_key(cx, e, t)


def learn_captured(cx: FnCtxt) -> None:
    name = cx.current().name
    for param, kind in cx.sought.get(name, {}).items():
        t = look_ahead(cx, param, kind)
        if t is not None:
            cx.filled_inside[name, param] = t


def report_early(cx: FnCtxt) -> None:
    for name in list(cx.early):
        known_key(cx, name)
        used_early(cx, name, look_ahead(cx, name, PARTIALS[type(cx.partial[name][1])][0]))
    for n in own_nodes(cx.current().node) if cx.unbound else ():
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and n.value in cx.unbound:
            learn_object(cx, n.targets[0], n.value)
        elif isinstance(n, ast.Subscript) and n in cx.entered and isinstance(n.slice, ast.Tuple):
            learn_object(cx, n, n.slice.elts[1])
    for n in own_nodes(cx.current().node) if cx.poisoned else ():
        if isinstance(n, ast.Assign) and (holds_empties(n.value) or holds_nones(n.value)):
            learn_display(cx, n.targets[0], n.value)
        elif isinstance(n, ast.Assign) and empty_table(n.value):
            learn_after_none(cx, n.targets[0], n.value)


def holds_empties(value: ast.expr) -> bool:
    held = own_parts(value)
    return bool(held) and all(map(empty_table, held)) and len(set(map(type, held))) == 1


def holds_nones(value: ast.expr) -> bool:
    held = value.elts if isinstance(value, ast.List) else value.values if isinstance(value, ast.Dict) else []
    return bool(held) and all(map(is_none, held))


def beside_none(t: Type | None) -> Type | None:
    if isinstance(t, DictT):
        return DictT(t.key, OptT(t.value))
    return ListT(OptT(t.elem)) if isinstance(t, ListT) else None


def learn_after_none(cx: FnCtxt, target: ast.expr, value: ast.expr) -> None:
    name = cx.bindings.key(target) if isinstance(target, ast.Name) else ""
    if name not in cx.poisoned or name not in cx.nones or name in cx.choices.optional:
        return
    t = look_ahead(cx, name, PARTIALS[type(value)][0])
    if t is not None:
        cx.choices.optional[name] = t
        raise Again()


def learn_display(cx: FnCtxt, target: ast.expr, value: ast.expr) -> None:
    name = cx.bindings.key(target) if isinstance(target, ast.Name) else ""
    if name not in cx.poisoned or name in cx.choices.tables:
        return
    t = look_ahead(cx, name, ListT if isinstance(value, ast.List | ast.ListComp) else DictT)
    t = beside_none(t) if holds_nones(value) else t
    if t is not None:
        cx.choices.tables[name] = t
        raise Again()


def ahead(cx: FnCtxt, place: Place, literal: ast.expr | None) -> Type | None:
    if literal is not None and type(literal) not in PARTIALS:
        return None
    lost, cx.poisoned = cx.poisoned, set()
    t = held(Uses(cx, place, apart=True), place, None if literal is None else PARTIALS[type(literal)][0])
    cx.poisoned = lost
    return t


def field_named(cx: FnCtxt, e: ast.Attribute) -> tuple[str, str] | None:
    if all(c.fields.get(e.attr) != PENDING for c in cx.classes.values()):
        return None
    with suppress(CompileError):
        return pending_field(cx, cx.bindings.copied(e))
    return None


def field_place(cx: FnCtxt, field: tuple[str, str]) -> Place:
    return lambda e: isinstance(e, ast.Attribute) and e.attr == field[1] and field_named(cx, e) == field


def is_told(cx: FnCtxt, where: Span) -> bool:
    given = cx.passed_types.get(where, [])
    return any(t != NONE for t in given) if where in cx.started else bool(given)


def learn_field(cx: FnCtxt, e: ast.Attribute) -> None:
    field = field_named(cx, e)
    where = None if field is None else field_start(cx, *field)
    if field is None or where is None or is_told(cx, where):
        return
    t = ahead(cx, field_place(cx, field), cx.started.get(where))
    if t is not None:
        learn(cx, *field, t)


def learn_module_table(cx: FnCtxt, e: ast.Name) -> None:
    name = cx.bindings.key(e)
    waiting = None if name in cx.tables else awaiting(cx, e, name)
    t = None if waiting is None else ahead(cx, named_place(cx, name), waiting[1])
    if t is not None:
        cx.tables[name] = [t]


def learn_outside(cx: FnCtxt) -> None:
    init = cx.funcs.get(INIT)
    fields = any(PENDING in c.fields.values() for c in cx.classes.values())
    for n in own_nodes(cx.current().node) if fields or (init is not None and init.waiting) else ():
        with suppress(CompileError):
            if isinstance(n, ast.Attribute):
                learn_field(cx, n)
            elif isinstance(n, ast.Name):
                learn_module_table(cx, n)


def ask_key(cx: FnCtxt, name: str, made: ast.Call) -> None:
    before, at = list(cx.errors.found), span_of(made)
    with cx.errors.within(cx.current().node):
        known_key(cx, name)
    if len(cx.errors.found) > len(before):
        here = [d for d in before if (d.span.line, d.span.col) == (at.line, at.col)]
        cx.errors.forget([cx.errors.outside_library(d) for d in here if d.code == Code.INVALID_GENERIC])


def chosen(cx: FnCtxt, name: str, t: Type | None) -> None:
    if t is not None and name not in cx.choices.tables:
        cx.choices.tables[name] = t
        raise Again()


def learn_object(cx: FnCtxt, target: ast.expr, made: ast.expr) -> None:
    place = target.value if isinstance(target, ast.Subscript) else target
    if items_of(cx, made) is None or not isinstance(place, ast.Name) or not isinstance(made, ast.Call):
        return
    name = cx.bindings.key(place)
    if place is not target:
        return chosen(cx, name, look_ahead(cx, name, DictT))
    lost, cx.poisoned = cx.poisoned, set()
    t = object_held(Uses(cx, named_place(cx, name)), named_place(cx, name), made)
    cx.poisoned = lost
    return ask_key(cx, name, made) if t is None else chosen(cx, name, t)
