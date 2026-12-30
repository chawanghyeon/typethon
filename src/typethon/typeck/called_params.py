import ast

from typethon.middle.program import Func, FunctionValue, Param
from typethon.middle.types import FLOAT, INFERRED, INT, NONE, FnT, Mode, Type
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import walk
from typethon.typeck.caller_evidence import Callers
from typethon.typeck.lineage import PENDING
from typethon.typeck.param_evidence import Evidence, one_of
from typethon.typeck.param_uses import receiver_of, stored_field


def one_type(found: list[Type]) -> Type | None:
    return FLOAT if {*found} == {INT, FLOAT} else one_of([*found])


def field_reads(callers: Callers, func: Func, name: str) -> list[tuple[Evidence, ast.expr]]:
    receiver, evidence = receiver_of(func), callers.of(func)
    around = [(use, evidence.parents.get(use)) for use in evidence.uses(name)]
    stored = [assigned_target(s) for use, s in around if isinstance(s, ast.Assign | ast.AnnAssign) and s.value is use]
    fields = {field for target in stored if (field := stored_field(target, receiver)) is not None}
    beside = [callers.of(f) for f in callers.funcs.values() if fields and f.owner == func.owner]
    return [
        (other, n)
        for other in beside
        for n in walk(other.body)
        if isinstance(n, ast.Attribute) and stored_field(n, receiver_of(other.func)) in fields
    ]


def called_with(callers: Callers, func: Func, name: str) -> tuple[Type, ...] | None:
    evidence = callers.of(func)
    reads = [*((evidence, use) for use in evidence.uses(name)), *field_reads(callers, func, name)]
    around = [(held, use, held.parents.get(use)) for held, use in reads]
    calls = [(held, e) for held, use, e in around if isinstance(e, ast.Call) and e.func is use]
    plain = all(not e.keywords and not any(isinstance(a, ast.Starred) for a in e.args) for _, e in calls)
    if not calls or not plain or len({len(e.args) for _, e in calls}) != 1:
        return None
    rows = zip(*([held.type_of(a) for a in e.args] for held, e in calls), strict=True)
    taken = [one_type([t for t in column if t is not None]) for column in rows]
    known = tuple(t for t in taken if t is not None)
    return known if len(known) == len(taken) else None


def given_result(callers: Callers, evidence: Evidence, made: FunctionValue, taken: tuple[Type, ...]) -> Type | None:
    held = callers.cx.lifted.get(made.func)
    names = [] if held is None else [a.arg for a in held.node.args.args]
    if held is None or not held.lam or len(names) != len(made.captures) + len(taken):
        return None
    types = [*map(evidence.type_of, made.captures), *taken]
    params = [Param(name, t or PENDING, Mode.READ) for name, t in zip(names, types, strict=True)]
    func = Func(made.func, params, INFERRED, held.node, lam=True)
    return Evidence(callers.cx, func, {**callers.shared}).result_of(func)


def from_given_lambdas(callers: Callers, func: Func, p: Param) -> Type | None:
    given = [(outer, a) for outer, _, a, spread in callers.arguments(func, p) if spread is None]
    lambdas = [(outer, a) for outer, a in given if isinstance(a, FunctionValue)]
    taken = called_with(callers, func, p.name) if lambdas else None
    if taken is None:
        return None
    gives = one_type([t for outer, a in lambdas if (t := given_result(callers, outer, a, taken)) not in (None, NONE)])
    return None if gives is None else FnT(taken, gives)
