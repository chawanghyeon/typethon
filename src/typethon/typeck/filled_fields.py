import ast
from collections.abc import Callable, Iterator

from typethon.middle.contracts import nameable
from typethon.middle.types import FLOAT, INT, JSONV, NONE, STR, DictT, ListT, SetT, Type, or_none, present
from typethon.syntax.calls import called_on, empty_table
from typethon.syntax.walk import walk
from typethon.typeck.field_evidence import holders_of
from typethon.typeck.param_evidence import Evidence, one_of, table_type
from typethon.typeck.state import FnCtxt

KINDS: dict[type[ast.expr], type] = {ast.List: ListT, ast.Dict: DictT, ast.Call: SetT}
Held = Callable[[ast.expr], bool]
Holders = list[tuple[Evidence, Held]]
Entry = tuple[ast.expr, ast.expr]


def entries(evidence: Evidence, held: Held) -> Iterator[Entry]:
    for n in walk(evidence.body):
        targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AugAssign) else []
        for target in targets:
            if isinstance(target, ast.Subscript) and held(target.value) and isinstance(n, ast.Assign | ast.AugAssign):
                yield target.slice, n.value
        table = called_on(n, "setdefault")
        if table is not None and held(table) and isinstance(n, ast.Call) and len(n.args) > 1:
            yield n.args[0], n.args[1]


def items(evidence: Evidence, held: Held) -> Iterator[ast.expr]:
    for call in evidence.calls:
        table = called_on(call, "append") or called_on(call, "add")
        if table is not None and held(table) and len(call.args) == 1:
            yield call.args[0]


def poured(evidence: Evidence, held: Held) -> Iterator[ast.expr]:
    for n in walk(evidence.body):
        if isinstance(n, ast.AugAssign) and held(n.target):
            yield n.value
        table = called_on(n, "extend") or called_on(n, "update")
        if table is not None and held(table) and isinstance(n, ast.Call) and len(n.args) == 1:
            yield n.args[0]


def looked_up(evidence: Evidence, held: Held) -> Iterator[ast.expr]:
    for n in walk(evidence.body):
        if isinstance(n, ast.Compare) and isinstance(n.ops[0], ast.In | ast.NotIn) and held(n.comparators[0]):
            yield n.left


def together(types: list[Type | None]) -> Type | None:
    known = [t for t in types if t is not None and t != NONE]
    t = FLOAT if {*known} == {INT, FLOAT} else one_of([*known])
    return t if t is None or NONE not in types else or_none(t)


def within(held: Held) -> Held:
    def inner(e: ast.expr) -> bool:
        table = e.value if isinstance(e, ast.Subscript) else called_on(e, "setdefault")
        return table is not None and held(table)

    return inner


def asked(holders: Holders) -> Type | None:
    return together([m.type_of(e) for m, held in holders for e in looked_up(m, held)])


def table_held(holders: Holders) -> Type | None:
    found = [(m, k, v) for m, held in holders for k, v in entries(m, held)]
    key = together([m.type_of(k) for m, k, _ in found]) or asked(holders)
    empty = next((v for _, _, v in found if empty_table(v)), None)
    value = together([m.type_of(v) for m, _, v in found if not empty_table(v)])
    if value is None and empty is not None and type(empty) in KINDS:
        value = contents([(m, within(held)) for m, held in holders], KINDS[type(empty)])
    return table_type(key, value)


def contents(holders: Holders, kind: type) -> Type | None:
    if kind is DictT:
        return table_held(holders)
    whole = together([m.type_of(e) for m, held in holders for e in poured(m, held)])
    item = together([m.type_of(e) for m, held in holders for e in items(m, held)])
    if item is None and isinstance(whole, ListT | SetT):
        item = whole.elem
    if item is None and kind is SetT:
        item = asked(holders)
    if item is None:
        return None
    return ListT(item) if kind is ListT else SetT(STR if item == JSONV else item)


def whole_program(cx: FnCtxt) -> list[Evidence]:
    shared: dict[str, Evidence] = {}
    return [Evidence(cx, f, shared) for f in cx.funcs.values() if f.node.lineno > 0]


def told(t: Type | None) -> Type | None:
    return t if t is not None and nameable(present(t) or t) else None


def held_as(evidence: Evidence, owner: str, field: str) -> Held:
    return lambda e: isinstance(e, ast.Attribute) and e.attr == field and owner in holders_of(evidence, e)


def filled_field(cx: FnCtxt, owner: str, field: str, start: ast.expr | None) -> Type | None:
    if start is None or type(start) not in KINDS:
        return None
    return told(contents([(m, held_as(m, owner, field)) for m in whole_program(cx)], KINDS[type(start)]))
