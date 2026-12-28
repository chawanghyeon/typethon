import ast
from collections import Counter
from collections.abc import Callable, Iterable, Sequence

from typethon.diagnostics.errors import span_of
from typethon.middle.program import Bindings, CallTarget, FnDef
from typethon.middle.special import MADE_IN_ORDER
from typethon.middle.types import Kind, Mode, immutable, is_copy, lent_empty
from typethon.mir.body import Assign, Copy, Keep, Local, Operand, Place, Ref, RefKind, Use
from typethon.mir.build_places import (
    address,
    detached,
    enclosed,
    guard_of,
    holding_of,
    is_global,
    is_stored,
    lendable,
    lender,
    local_named,
    type_of,
    waiting_on,
)
from typethon.mir.build_state import BodyBuilder
from typethon.syntax.astutil import E, given_for, takes_receiver_last
from typethon.syntax.calls import call_args
from typethon.syntax.expressions import access_path, impure, is_place, leaves
from typethon.syntax.walk import walk

KEYED = ("__getitem__", "__delitem__")
Reader = Callable[[BodyBuilder, ast.expr], Operand]


def may_overlap(one: ast.expr, other: ast.expr, bindings: Bindings) -> bool:
    for x, y in zip(access_path(one), access_path(other), strict=False):
        if isinstance(x, ast.Name) and isinstance(y, ast.Name) and bindings.key(x) == bindings.key(y):
            continue
        if isinstance(x, ast.Attribute) and isinstance(y, ast.Attribute):
            if x.attr != y.attr:
                return False
            continue
        if not isinstance(x, ast.Subscript) or not isinstance(y, ast.Subscript):
            return False
    return True


def in_order(
    b: BodyBuilder, parts: list[ast.expr], read: Reader, call: int | None = None, after: Sequence[ast.expr] = ()
) -> list[Operand]:
    made: dict[int, Operand] = {}
    guards: list[Keep] = []
    crossing = crossing_parts(b, [*parts, *after])
    for i, part in enumerate(parts):
        later = [*parts[i + 1 :], *after] if part in crossing else []
        if later and taken_last(b, part, later):
            guards.append(waiting_on(b, part))
        elif part in crossing and changed_beside(b, part, parts, later):
            made[i] = copied_ref(b, part, call)
        else:
            made[i] = read(b, part)
    for guard in guards:
        b.push(guard)
    return [made[i] if i in made else read(b, part) for i, part in enumerate(parts)]


def defaults_in_order(
    b: BodyBuilder, target: CallTarget, args: list[ast.expr], written: list[ast.expr]
) -> list[ast.expr]:
    func = b.prog.funcs.get(target.name) if isinstance(target, FnDef) else None
    names = None if func is None else vars(func.node).get(MADE_IN_ORDER)
    if func is None or names is None:
        return [a for a in args if a not in written]
    given = dict(zip([p.name for p in func.params], args, strict=True))
    return [given[name] for name in names if given[name] not in written]


def taken_beside(b: BodyBuilder, packed: ast.expr, given: list[ast.expr]) -> bool:
    key, inside = b.prog.bindings.key, {*walk(packed)}
    taken = {key(n) for n in inside if isinstance(n, ast.Name) and takes(b, n)}
    beside = [n for part in given for n in walk(part) if isinstance(n, ast.Name) and n not in inside]
    return any(key(n) in taken for n in beside)


def made_early(b: BodyBuilder, packed: ast.expr, given: list[ast.expr]) -> bool:
    if impure(packed):
        return not taken_beside(b, packed, given)
    return not any(isinstance(n, ast.Name) and takes(b, n) for n in walk(packed))


def written_parts(b: BodyBuilder, given: list[ast.expr], args: list[ast.expr]) -> list[ast.expr]:
    packed = [a for a in args if a not in given]
    if packed and any(map(impure, given)):
        early = [a for a in packed if made_early(b, a, given)]
        holder = {part: a for a in early for part in walk(a)} | {a: a for a in args}
        parts = [part.value if isinstance(part, ast.Starred) else part for part in given]
        given = [*dict.fromkeys(holder.get(part, part) for part in parts)]
    return [a for a in given if a in args]


def written_order(b: BodyBuilder, e: ast.Call, receiver: list[ast.expr], args: list[ast.expr]) -> list[ast.expr]:
    known = {given_for(a): a for a in args}
    given = [known.get(given_for(part), part) for part in [e.func, *receiver, *call_args(e)]]
    written = written_parts(b, given, args)
    target = b.prog.calls[e]
    order = [*written, *defaults_in_order(b, target, args, written)]
    params = b.prog.funcs[target.name].params if isinstance(target, FnDef) and target.name in b.prog.funcs else []
    captured = args[: sum(p.captured for p in params)]
    given = [a for a in order if a not in captured]
    return [*given, *captured] if any(map(impure, given)) else order


def argument_order(b: BodyBuilder, e: ast.Call, order: list[ast.expr]) -> tuple[list[ast.expr], list[ast.expr]]:
    if takes_receiver_last(e) and impure(order[0]):
        return [*order[1:], order[0]], []
    stored = e in b.prog.reflected
    keys = order[1:-1] if stored else order[1:]
    late = any(impure(key) and key not in b.given for key in keys)
    by_key = isinstance(e.func, ast.Attribute) and e.func.attr in KEYED and e in b.prog.receivers
    if not stored and not (by_key and late):
        return order, []
    stepped = any(isinstance(part, ast.Subscript) for part in access_path(order[0]))
    if not is_stored(b, order[0]) or impure(order[0]) or (late and stepped):
        return ([order[-1], *order[:-1]] if stored else order), []
    return order[::-1], keys


def after_keys(b: BodyBuilder, order: list[ast.expr], keys: list[ast.expr], read: Reader) -> list[Operand]:
    ops: list[Operand] = []
    for part in order:
        guard = guard_of(b, order[-1], part) if part in keys else None
        ops.append(read(b, part))
        if guard is not None:
            b.push(guard)
    return ops


def crossing_parts(b: BodyBuilder, parts: list[ast.expr]) -> set[ast.expr]:
    stored = [leaf for part in parts for leaf in leaves(part) if lendable(b, leaf)]
    if len(parts) < 2 or all(is_copy(type_of(b, leaf)) for leaf in stored):
        return set()
    key = b.prog.bindings.key
    named = {part: {key(n) for n in walk(part) if isinstance(n, ast.Name)} for part in parts}
    given = Counter(name for names in named.values() for name in names)
    crossed = {name for name, count in given.items() if count > 1 or is_global(b, b.vars.get(name))}
    return {part for part, names in named.items() if names & crossed}


def taken_last(b: BodyBuilder, part: ast.expr, later: list[ast.expr]) -> bool:
    path = access_path(part)
    local = local_named(b, path[0])
    found = all(isinstance(step, ast.Name | ast.Attribute) and stands(b, step) for step in path)
    if local is None or not found or holding_of(b, part) is not None or immutable(type_of(b, part)):
        return False
    if b.prog.uses.get(part) is Mode.OWN:
        return moved_last(b, part, local, later)
    if enclosed(b, part):
        return False
    running = any(map(impure, later))
    return running and (is_global(b, local) or overlaps_any(b, part, changed_in(b, later)))


def stands(b: BodyBuilder, e: ast.expr) -> bool:
    return is_stored(b, e) and e not in b.prog.lookups and e not in b.given


def moved_last(b: BodyBuilder, name: ast.expr, local: Local, later: list[ast.expr]) -> bool:
    decl = b.locals[local]
    parts = [n for part in later for n in walk(part) if is_place(n)]
    again = overlapping(b, name, parts)
    if not again or not isinstance(name, ast.Name) or decl.kind not in (Kind.LOCAL, Kind.OWN):
        return False
    if decl.ref is not None or any(not isinstance(n.ctx, ast.Load) or takes(b, n) for n in again):
        return False
    lent = [leaf for part in later for leaf in leaves(part) if not immutable(type_of(b, leaf))]
    return not overlaps_any(b, name, [source for leaf in lent for source in lent_sources(b, leaf)])


def takes(b: BodyBuilder, e: ast.expr) -> bool:
    return b.prog.uses.get(e) is Mode.OWN and not immutable(type_of(b, e))


def overlaps_any(b: BodyBuilder, e: ast.expr, others: Iterable[ast.expr]) -> bool:
    return bool(overlapping(b, e, others))


def overlapping(b: BodyBuilder, e: ast.expr, others: Iterable[E]) -> list[E]:
    return [other for other in others if may_overlap(other, e, b.prog.bindings)]


def changed_in(b: BodyBuilder, parts: list[ast.expr]) -> list[ast.expr]:
    inside = [n for part in parts if impure(part) for n in walk(part) if isinstance(n, ast.expr)]
    return [n for n in inside if b.prog.uses.get(n) is Mode.INOUT]


def given_in(parts: list[ast.expr]) -> list[ast.expr]:
    return [n.target for part in parts for n in walk(part) if isinstance(n, ast.NamedExpr)]


def changed_beside(b: BodyBuilder, part: ast.expr, parts: list[ast.expr], later: list[ast.expr]) -> bool:
    prog, t = b.prog, type_of(b, part)
    remade = enclosed(b, part) or part in prog.value_reads or part in b.given
    if prog.uses.get(part) is not Mode.READ or remade or is_copy(t) or not immutable(t):
        return False
    if part in prog.lookups and lent_empty(t):
        return False
    beside = [p for p in parts if p is not part and (prog.uses.get(p) is Mode.INOUT or takes(b, p))]
    changed = [*beside, *changed_in(b, later), *given_in(later)]
    return any(overlaps_any(b, source, changed) for leaf in leaves(part) for source in lent_sources(b, leaf))


def lent_sources(b: BodyBuilder, e: ast.expr) -> list[ast.expr]:
    if e not in b.prog.lookups:
        return [e.target if isinstance(e, ast.NamedExpr) else e] if is_stored(b, e) else []
    call = lender(b, e)
    given = [*([call.func.value] if isinstance(call.func, ast.Attribute) else []), *call_args(call)]
    return [source for part in given for leaf in leaves(part) for source in lent_sources(b, leaf)]


def copied_ref(b: BodyBuilder, e: ast.expr, call: int | None) -> Operand:
    t, view, where = type_of(b, e), b.prog.views.get(e), span_of(e)
    made, ref = b.temp(t, e), b.temp(view or t, e, RefKind.SHARED)
    b.push(Assign(Place(made), Use(Copy(address(b, e))), where))
    b.scope.append(made)
    b.push(Assign(Place(ref), Ref(Place(made), RefKind.SHARED, call, view), where))
    return Copy(Place(ref))


def detached_from(b: BodyBuilder, target: ast.expr, values: list[ast.expr]) -> dict[ast.expr, Operand]:
    return {v: detached(b, v, span_of(v)) for v in overlapping(b, target, values)}
