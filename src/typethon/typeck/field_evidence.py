import ast

from typethon.middle.types import FnT, Type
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
