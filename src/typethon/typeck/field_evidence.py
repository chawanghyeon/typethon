import ast

from typethon.middle.program import Func
from typethon.middle.types import Type
from typethon.syntax.expressions import named
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import walk
from typethon.typeck.param_evidence import Evidence, one_of
from typethon.typeck.param_uses import handed, receiver_of, stored_field, usable
from typethon.typeck.state import FnCtxt


def shown_in(cx: FnCtxt, func: Func, field: str) -> list[Type]:
    receiver = receiver_of(func)
    reads = [n for n in walk(func.node) if isinstance(n, ast.Attribute) and n.attr == field]
    uses = [n for n in reads if named(n.value, (receiver,)) and isinstance(n.ctx, ast.Load)]
    if not uses:
        return []
    evidence, local = Evidence(cx, func), bound_names(func.node)
    calls = [n for n in walk(func.node) if isinstance(n, ast.Call)]
    given = [t for call in calls for a, t in handed(cx, func, call, local) if a in uses]
    return [t for t in [*given, *(t for use in uses for t in evidence.shown_by(use))] if t is not None and usable(t)]


def field_from_uses(cx: FnCtxt, owner: str, field: str) -> Type | None:
    methods = [f for f in cx.funcs.values() if f.owner == owner and f.receiver]
    return one_of([t for f in methods for t in shown_in(cx, f, field)])


def type_from_field(cx: FnCtxt, func: Func, name: str) -> Type | None:
    if func.owner is None:
        return None
    given = [s for s in walk(func.node) if isinstance(s, ast.Assign | ast.AnnAssign)]
    kept = [stored_field(assigned_target(s), receiver_of(func)) for s in given if named(assigned_value(s), (name,))]
    return one_of([field_from_uses(cx, func.owner, field) for field in kept if field is not None])
