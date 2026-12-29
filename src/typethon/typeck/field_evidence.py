import ast
from collections.abc import Collection, Iterator

from typethon.middle.program import Func
from typethon.middle.types import FLOAT, ClassT, DynT, FnT, OptT, Type, present
from typethon.syntax.calls import empty_table
from typethon.syntax.expressions import named
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import walk
from typethon.typeck.param_evidence import Evidence, one_of
from typethon.typeck.param_uses import handed, receiver_of, stored_field, usable
from typethon.typeck.state import FnCtxt


def shown_in(evidence: Evidence, field: str) -> list[Type]:
    cx, func = evidence.cx, evidence.func
    receiver = receiver_of(func)
    reads = [n for n in walk(evidence.body) if isinstance(n, ast.Attribute) and n.attr == field]
    uses = [n for n in reads if named(n.value, (receiver,)) and isinstance(n.ctx, ast.Load)]
    given = [pair for call in evidence.calls for pair in handed(cx, func, call, evidence.local, guess=True)]
    taken = [t for a, t in given if any(a is use for use in uses)]
    shown = [*taken, *(t for use in uses for t in evidence.shown_by(use))]
    return [t for t in shown if t is not None and (usable(t) or isinstance(t, FnT))]


def field_from_uses(evidence: Evidence, owner: str, field: str) -> Type | None:
    methods = [f for f in evidence.cx.funcs.values() if f.owner == owner and f.receiver]
    return one_of([t for f in methods for t in shown_in(evidence.other(f), field)])


def field_of(cx: FnCtxt, owner: str, field: str) -> Type | None:
    first = next((f for f in cx.funcs.values() if f.owner == owner and f.receiver), None)
    return None if first is None else field_from_uses(Evidence(cx, first), owner, field)


def type_from_field(evidence: Evidence, name: str) -> Type | None:
    func = evidence.func
    if func.owner is None:
        return None
    evidence.start()
    given = [s for s in walk(evidence.body) if isinstance(s, ast.Assign | ast.AnnAssign)]
    kept = [stored_field(assigned_target(s), receiver_of(func)) for s in given if named(assigned_value(s), (name,))]
    return one_of([field_from_uses(evidence, func.owner, field) for field in kept if field is not None])


def is_init(func: Func) -> bool:
    return func.name == f"{func.owner}.__init__"


def own_name(evidence: Evidence) -> str:
    if not is_init(evidence.func):
        return receiver_of(evidence.func)
    stored = [n.value for n in walk(evidence.body) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)]
    known = evidence.params.keys() | evidence.local
    return next((e.id for e in stored if isinstance(e, ast.Name) and e.id not in known), "")


def plainly_typed(evidence: Evidence, value: ast.expr) -> Type | None:
    names = [n for n in walk(value) if isinstance(n, ast.Name) and n.id in evidence.local | evidence.params.keys()]
    params = [evidence.params.get(n.id) for n in names]
    stored = {n.id for n in evidence.nodes if isinstance(n.ctx, ast.Store)}
    if any(p is None or p.name in stored or not usable(p.type) for p in params) or empty_table(value):
        return None
    tested = [p.name for p in params if p is not None and isinstance(p.type, OptT)]
    if any(sum(n.id == name for n in evidence.nodes) > 1 for name in tested):
        return None
    return evidence.type_of(value)


def field_from_start(cx: FnCtxt, owner: str, field: str) -> Type | None:
    methods = [Evidence(cx, f) for f in cx.funcs.values() if f.owner == owner and (f.receiver or is_init(f))]
    given = [(m, s) for m in methods for s in walk(m.body) if isinstance(s, ast.Assign | ast.AnnAssign | ast.AugAssign)]
    kept = [
        None if s.value is None else m.type_of(s.value) if isinstance(s, ast.AugAssign) else plainly_typed(m, s.value)
        for m, s in given
        if stored_field(s.target if isinstance(s, ast.AugAssign) else assigned_target(s), own_name(m)) == field
    ]
    return None if None in kept else one_of(kept)


def holders_of(evidence: Evidence, target: ast.Attribute) -> list[str]:
    cx, func = evidence.cx, evidence.func
    if func.owner is not None and named(target.value, (own_name(evidence),)):
        return [func.owner]
    held = present(evidence.type_of(target.value))
    if held is not None:
        return [held.name] if isinstance(held, ClassT | DynT) else []
    found = [name for name, c in cx.classes.items() if target.attr in c.fields or target.attr in untyped_in(cx, name)]
    return found if len(found) == 1 else []


def untyped_in(cx: FnCtxt, owner: str) -> Collection[str]:
    return cx.lowered.untyped.get(owner, {})


def made_float(evidence: Evidence) -> Iterator[tuple[str, str]]:
    for s in walk(evidence.body):
        if isinstance(s, ast.AugAssign) and isinstance(s.target, ast.Attribute):
            if isinstance(s.op, ast.Div) or evidence.scalar(s.value) == FLOAT:
                yield from ((owner, s.target.attr) for owner in holders_of(evidence, s.target))


def float_fields(cx: FnCtxt) -> set[tuple[str, str]]:
    if cx.float_fields is None:
        shared: dict[str, Evidence] = {}
        written = [f for f in cx.funcs.values() if f.node.lineno > 0]
        cx.float_fields = {found for f in written for found in made_float(Evidence(cx, f, shared))}
    return cx.float_fields


def reads_float(cx: FnCtxt, e: ast.expr) -> bool:
    held = present(cx.types.get(e.value)) if isinstance(e, ast.Attribute) else None
    if (
        not isinstance(e, ast.Attribute)
        or not isinstance(held, ClassT | DynT)
        or e.attr not in untyped_in(cx, held.name)
    ):
        return False
    return (held.name, e.attr) in float_fields(cx)
