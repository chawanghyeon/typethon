import ast
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field

from typethon.diagnostics.errors import CompileError
from typethon.middle.types import (
    DictT,
    ListT,
    Mode,
    OptT,
    SetT,
    Type,
    UnionT,
    VarTupleT,
    dict_type,
    present,
    set_type,
)
from typethon.syntax.astutil import order_of
from typethon.syntax.calls import empty_table, method_call
from typethon.syntax.expressions import leaves, named
from typethon.syntax.walk import Transformer, own_nodes, walk
from typethon.typeck.choices import Again
from typethon.typeck.instances import instance_of, unify_type
from typethon.typeck.open_types import PARTIALS, item_value, used_early, with_nones
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_reads import require_key

Place = Callable[[ast.expr], bool]
USES = (ast.Assign, ast.AugAssign, ast.Call, ast.Subscript)
POURS = {"extend": ListT, "update": DictT}


@dataclass
class Uses:
    cx: FnCtxt
    root: Place
    nodes: list[ast.AST] = field(init=False)

    def __post_init__(self) -> None:
        self.nodes = sorted((n for n in own_nodes(self.cx.current().node) if isinstance(n, USES)), key=order_of)

    def names(self, e: ast.expr) -> bool:
        return any(isinstance(n, ast.expr) and self.root(n) for n in walk(e))

    def tests(self, e: ast.expr) -> bool:
        guards = [n.test for n in own_nodes(self.cx.current().node) if isinstance(n, ast.If)]
        return isinstance(e, ast.Name) and any(named(n, (e.id,)) for test in guards for n in walk(test))

    def read(self, e: ast.expr) -> Type | None:
        with suppress(CompileError):
            return self.cx.enter.expr(self.cx, e, None, Mode.READ)
        return None

    def kept(self, e: ast.expr) -> Type | None:
        with suppress(CompileError):
            return item_value(self.cx, e, None)
        return None


class Defaults(Transformer):
    def __init__(self, uses: Uses) -> None:
        self.uses = uses

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        call = method_call(node)
        known = call is not None and call[1].attr == "get" and self.uses.names(call[1].value)
        return node.args[1] if known and len(node.args) == 2 else node


def entry_of(place: Place) -> Place:
    return lambda e: isinstance(e, ast.Subscript) and not isinstance(e.slice, ast.Slice) and place(e.value)


def list_or_set(uses: Uses, n: ast.AST, place: Place) -> Type | None:
    call = method_call(n) if isinstance(n, ast.Call) else None
    if call is None or len(call[0].args) != 1 or call[0].keywords or not place(call[1].value):
        return None
    given, name = call[0].args[0], call[1].attr
    if name in POURS:
        return poured(uses, given, POURS[name])
    item = uses.kept(given) if name in ("append", "add") else None
    if item is None:
        return None
    return ListT(item) if name == "append" else set_type(item, given)


def poured(uses: Uses, value: ast.expr, kind: type) -> Type | None:
    held = uses.read(value)
    return held if isinstance(held, kind) and not isinstance(held, VarTupleT) else None


def items_held(uses: Uses, place: Place) -> Type | None:
    for n in uses.nodes:
        added = isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Add) and place(n.target)
        found = poured(uses, n.value, ListT) if added else list_or_set(uses, n, place)
        if found is not None:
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


def value_of(uses: Uses, entry: Place) -> Type | None:
    given = list(values_given(uses, entry))
    for value in given:
        t = None if empty_table(value) or uses.names(value) else uses.kept(value)
        if t is not None:
            return t
    kinds = {PARTIALS[type(value)][0] for value in given if empty_table(value)}
    inner = held(uses, entry, kinds.pop() if len(kinds) == 1 else None)
    if inner is not None or kinds:
        return inner
    later = [Defaults(uses).visit(uses.cx.bindings.copied(value)) for value in given if uses.names(value)]
    changes = [n.value for n in uses.nodes if isinstance(n, ast.AugAssign) and entry(n.target)]
    return next((t for value in [*later, *changes] if (t := uses.kept(value)) is not None), None)


def held(uses: Uses, place: Place, kind: type | None) -> Type | None:
    found = None
    with suppress(CompileError):
        found = items_held(uses, place)
    if found is None and kind in (DictT, None):
        entry = entry_of(place)
        key = key_of(uses, entry)
        value = None if key is None else value_of(uses, entry)
        with suppress(CompileError):
            found = None if key is None or value is None else dict_type(key[0], value, key[1])
    return found if kind is None or isinstance(found, kind) else None


def named_place(cx: FnCtxt, name: str) -> Place:
    return lambda e: isinstance(e, ast.Name) and cx.bindings.key(e) == name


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
    place = named_place(cx, name)
    key = key_of(Uses(cx, place), entry_of(place))
    cx.poisoned = lost
    if key is not None:
        require_key(cx, key[1], key[0])


def report_early(cx: FnCtxt) -> None:
    for name in list(cx.early):
        known_key(cx, name)
        used_early(cx, name, look_ahead(cx, name, PARTIALS[type(cx.partial[name][1])][0]))
    for n in own_nodes(cx.current().node) if cx.unbound else ():
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and n.value in cx.unbound:
            learn_object(cx, n.targets[0], n.value)


def learn_object(cx: FnCtxt, target: ast.expr, made: ast.Call) -> None:
    template, bound = cx.unbound.pop(made)
    items = cx.libraries.contained.get(cx.errors.shown.get(template, ""))
    pattern = None if items is None else cx.classes[template].fields.get(items)
    if not isinstance(target, ast.Name) or not isinstance(pattern, DictT | ListT | SetT):
        return
    name = cx.bindings.key(target)
    t = look_ahead(cx, name, type(pattern))
    if t is None or name in cx.choices.tables:
        return
    with suppress(CompileError):
        unify_type(cx, pattern, t, bound, made)
        params = cx.generic_classes[template]
        if all(p in bound for p in params):
            cx.choices.tables[name] = instance_of(cx, template, tuple(bound[p] for p in params), made)
            raise Again()
