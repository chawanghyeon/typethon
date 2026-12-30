import ast
from collections.abc import Callable, Iterator

from typethon.diagnostics.errors import CompileError, Fix
from typethon.middle.contracts import nameable, typed_target
from typethon.middle.types import JSONV, NONE, DictT, ListT, OptT, ParamT, SetT, Type, components, or_none, present
from typethon.syntax.calls import call_args, called_on
from typethon.syntax.expressions import is_none
from typethon.syntax.rebinding import start
from typethon.syntax.walk import walk
from typethon.typeck.caller_evidence import Callers, spread_over
from typethon.typeck.filled_fields import held_as
from typethon.typeck.instances import instance_of, made_instance, unify_type
from typethon.typeck.lineage import generic_in
from typethon.typeck.param_evidence import Evidence, one_of
from typethon.typeck.param_uses import receiver_of, stored_field
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import named_place

Held = Callable[[ast.expr], bool]
Given = tuple[Type, ast.expr, Type | None]


def given_to(evidence: Evidence, pattern: Type, a: ast.expr) -> Given:
    t = NONE if is_none(a) else evidence.type_of(a)
    if type(pattern) is ListT and not isinstance(t, ListT):
        return pattern.elem, a, evidence.item_of(a)
    return pattern, a, t


def filled_with(evidence: Evidence, template: str, held: Held) -> Iterator[Given]:
    for call in evidence.calls:
        if not isinstance(call.func, ast.Attribute) or not held(call.func.value):
            continue
        method = evidence.cx.funcs.get(f"{template}.{call.func.attr}")
        taken = [] if method is None else method.params[bool(method.receiver) :]
        for a, p in zip(call.args, taken, strict=False):
            if generic_in(evidence.cx, p.type):
                yield given_to(evidence, p.type, a)


def stored_in(evidence: Evidence, pattern: Type, held: Held) -> Iterator[tuple[Type, ast.expr]]:
    if isinstance(pattern, ListT | SetT):
        for call in evidence.calls:
            table = called_on(call, "append") or called_on(call, "add")
            if table is not None and held(table) and len(call.args) == 1:
                yield pattern.elem, call.args[0]
    if not isinstance(pattern, DictT):
        return
    for n in walk(evidence.body):
        if isinstance(n, ast.Subscript) and held(n.value):
            yield pattern.key, n.slice
        elif isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Subscript) and held(n.targets[0].value):
            yield pattern.value, n.value

    def held_value(e: ast.expr) -> bool:
        return isinstance(e, ast.Subscript) and held(e.value)

    yield from stored_in(evidence, pattern.value, held_value)
    made = made_instance(evidence.cx, pattern.value)
    if made is not None:
        items = dict(zip(evidence.cx.generic_classes[made.template], made.args, strict=True))
        given = filled_with(evidence, made.template, held_value)
        yield from ((items[p.name], a) for p, a, _ in given if isinstance(p, ParamT))


def unknown_key(t: Type) -> bool:
    return t == JSONV or any(map(unknown_key, components(t)))


def told_by_stores(cx: FnCtxt, holders: list[tuple[Evidence, Held]], made: ast.Call, template: str) -> Type | None:
    held = cx.classes[template].fields.get(cx.libraries.contained.get(cx.errors.shown.get(template, ""), ""), NONE)
    found = [(kind, m.type_of(e)) for m, place in holders for kind, e in stored_in(m, held, place)]
    if isinstance(held, DictT) and any(t is not None and unknown_key(t) for kind, t in found if kind == held.key):
        return None
    bound = dict(cx.unbound[made][1]) if made in cx.unbound else {}
    for pattern in dict.fromkeys(kind for kind, _ in found):
        given = [t for kind, t in found if kind == pattern]
        t = one_of([t for t in given if t != NONE])
        if t is not None and nameable(present(t) or t):
            unify_type(cx, pattern, or_none(t) if NONE in given else t, bound, made)
    params = cx.generic_classes[template]
    return instance_of(cx, template, tuple(bound[p] for p in params), made) if bound.keys() >= {*params} else None


def told_by(cx: FnCtxt, template: str, given: list[Given]) -> Type | None:
    params, bound = cx.generic_classes[template], dict[str, Type]()
    nones = any(t == NONE for _, _, t in given)
    known = [(pattern, a, t) for pattern, a, t in given if t != NONE]
    if not known or len(params) != 1 or one_of([t for _, _, t in known]) is None or None in [t for _, _, t in known]:
        return None
    for pattern, a, t in known:
        if t is not None:
            unify_type(cx, pattern, t, bound, a)
    item = bound.get(params[0])
    if item is None or not nameable(present(item) or item):
        return None
    return instance_of(cx, template, (OptT(item) if nones and not isinstance(item, OptT) else item,), known[0][1])


def handed_to(callers: Callers, evidence: Evidence, held: Held) -> Iterator[tuple[Evidence, str]]:
    for call in evidence.calls:
        callee = callers.callee(evidence, call) if any(map(held, call_args(call))) else None
        if callee is not None and callee.node.lineno > 0:
            yield from (
                (callers.of(callee), p.name) for a, p, spread in spread_over(callee, call) if held(a) and not spread
            )


def followed(cx: FnCtxt, holders: list[tuple[Evidence, Held]]) -> list[tuple[Evidence, Held]]:
    callers, found, seen = Callers(cx), [*holders], set[tuple[str, str]]()
    for evidence, held in found:
        for other, name in handed_to(callers, evidence, held):
            if (other.func.name, name) not in seen:
                seen.add((other.func.name, name))
                found.append((other, named_place(cx, name)))
    return found


def filled_fix(cx: FnCtxt, made: ast.Call, template: str) -> Fix | None:
    func = cx.current()
    evidence = Evidence(cx, func)
    kept = next((s for s in evidence.assigns if start(s.value) == start(made) and len(s.targets) == 1), None)
    if kept is None or func.node.lineno <= 0:
        return None
    target = kept.targets[0]
    field = stored_field(target, receiver_of(func))
    if field is not None and func.owner is not None:
        written = [evidence.other(f) for f in cx.funcs.values() if f.node.lineno > 0]
        holders = [(m, held_as(m, func.owner, field)) for m in written]
    elif isinstance(target, ast.Name):
        holders = [(evidence, named_place(cx, cx.bindings.key(target)))]
    else:
        return None
    holders = followed(cx, holders)
    given = [g for m, held in holders for g in filled_with(m, template, held)]
    try:
        t = told_by_stores(cx, holders, made, template) or told_by(cx, template, given)
    except CompileError:
        return None
    return None if t is None else typed_target(cx.errors, target, t, "the type of what it is given")
