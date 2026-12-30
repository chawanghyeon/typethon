import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, Note, error_at, error_in, help_only, replaced, span_of
from typethon.middle.contracts import contract_fix, in_signature
from typethon.middle.program import DerivedFn, Func, Param, ParamKind
from typethon.middle.special import nearest_dataclass, shown_by_class
from typethon.middle.types import (
    JSONV,
    NONE,
    OPENED,
    REBASED,
    WIDENED,
    AsyncIterT,
    ClassT,
    CoroT,
    DynT,
    IterT,
    LitT,
    Mode,
    NewT,
    OpaqueT,
    OptT,
    ParamT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    diverges,
    has_error,
    immutable,
    json_shaped,
    members_of,
    or_none,
    present,
    required_type,
    show,
    wrapped_by,
)
from typethon.syntax.expressions import leaves
from typethon.typeck.lineage import (
    ancestor_classes,
    below,
    conforming,
    generic_in,
    holders,
    holds,
    lineage,
    unresolved,
)
from typethon.typeck.narrowing import held_members, possible
from typethon.typeck.places import gives_place
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import require_settled, variable
from typethon.validate.class_shape import members

CONTRACTS = {Mode.READ: "read-only", Mode.INOUT: "as `inout[...]`", Mode.OWN: "as `own[...]`"}
STANDS_IN = "a subclass object stands in for its base only with each of the base's fields at the same type"


def recast(t: Type, target: Type | None) -> tuple[ClassT | DynT, DynT] | None:
    if isinstance(target, DynT) and isinstance(t, ClassT | DynT) and t != target:
        return t, target
    return None


def picks_member(t: Type, expected: Type | None) -> bool:
    from_union = isinstance(expected, OptT) and isinstance(present(t), UnionT)
    return from_union or (isinstance(present(expected), UnionT) and isinstance(t, OptT | UnionT))


def takes_whole(t: OptT, expected: Type) -> bool:
    members = members_of(required_type(expected))
    if t == expected or not picks_member(t, expected) or any(isinstance(m, LitT | NewT) for m in members):
        return False
    return all(m == NONE or (m in members and immutable(m)) for m in possible({}, "", t))


def widened(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
    target = present(expected)
    if use is Mode.INOUT or expected is None or target is None or not picks_member(t, expected):
        return None
    members = target.members if isinstance(target, UnionT) else (target,)
    held, taken = held_members(cx, e, t), [*members, *([NONE] if isinstance(expected, OptT) else [])]
    refined = any(isinstance(m, LitT | NewT) for m in members)
    if t == expected or wrapped_by(t, expected) or refined or any(m not in taken for m in held):
        return None
    lasting = any(gives_place(cx, part) or part in cx.lookups for part in leaves(e))
    if not all(m == NONE or immutable(m) or (not lasting and json_shaped(m, set())) for m in held):
        return None
    cx.json_calls[e], cx.value_reads[e] = DerivedFn(WIDENED), expected
    return expected


def rebased(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
    held, target = present(t), present(expected)
    if use is Mode.INOUT or expected is None or target is None or not isinstance(held, OpaqueT):
        return None
    if target not in held.rules.bases or (isinstance(t, OptT) and not isinstance(expected, OptT)):
        return None
    cx.json_calls[e], cx.value_reads[e] = DerivedFn(REBASED), expected
    return expected


def opened(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
    target = present(expected)
    if use is Mode.INOUT or expected is None or not isinstance(target, VarTupleT) or type(t) is not TupleT:
        return None
    if not t.elems or set(t.elems) != {target.elem} or not immutable(target.elem):
        return None
    cx.json_calls[e], cx.value_reads[e] = DerivedFn(OPENED), expected
    return expected


def moved_whole(cx: FnCtxt, e: ast.Name, t: Type, expected: Type | None) -> Type:
    var = variable(cx, e)[1]
    if var is None:
        return t
    pair = recast(t, present(var.type))
    if pair is None:
        return t
    source, declared = pair
    target = present(expected)
    if holds(cx, target, source):
        cx.known[e] = source.name
        return declared
    raise error_at(
        e,
        Code.MOVE_OUT_OF_BORROW,
        f"`{e.id}` is a `{source.name}` only while the `isinstance` test holds, so it moves only where "
        f"a `{declared.name}` or another class `{source.name}` inherits from is taken",
        help_only(f"copy it with `copy.deepcopy({e.id})`"),
    )


def member_target(cx: FnCtxt, t: Type, expected: Type | None) -> Type | None:
    union = present(expected)
    if not isinstance(union, UnionT) or t in union.members or not isinstance(t, ClassT | DynT):
        return expected
    found = [m for m in union.members if holds(cx, m, t)]
    return found[0] if found else expected


def protocol_problem(cx: FnCtxt, t: Type, proto: str) -> str | None:
    found = cx.classes.get(cx.bounds.get(t.name, t.name)) if isinstance(t, ClassT | DynT) else None
    if found is None:
        return f"`{show(t)}` is not a class, so it has no members to fit `{proto}`"
    wanted = cx.classes[proto]
    for field, ft in wanted.fields.items():
        if found.fields.get(field) != ft:
            return f"`{found.name}` has no field `{field}` of type {show(ft)}"
    for method in members(wanted.node):
        problem = method_problem(cx, found.name, proto, method)
        if problem is not None:
            return problem
    return None


def comparable(t: Type) -> Type:
    return replace(t, func="") if isinstance(t, CoroT | IterT) else t


def said(func: Func, param: Param) -> str:
    return f"`{func.name}` takes `{param.name}`"


def parameter_difference(got: Func, want: Func) -> str | None:
    if len(got.params) != len(want.params):
        return f"`{got.name}` takes {len(got.params)} parameters, not {len(want.params)}"
    for mine, theirs in zip(got.params, want.params, strict=True):
        if mine is not got.params[0] and mine.type != theirs.type:
            return f"{said(got, mine)} as {show(mine.type)}, not {show(theirs.type)}"
        if mine.mode is not theirs.mode:
            return f"{said(got, mine)} {CONTRACTS[mine.mode]}, and {said(want, theirs)} {CONTRACTS[theirs.mode]}"
    return None


def difference(got: Func, want: Func) -> str | None:
    if got.decorator != want.decorator:
        kinds = [f"a `@{f.decorator}`" if f.decorator else "a plain method" for f in (got, want)]
        return f"`{got.name}` is {kinds[0]}, not {kinds[1]}"
    if got.generator != want.generator and type(got.ret) is not type(want.ret):
        made, other = (got, want) if got.generator else (want, got)
        return f"`{made.name}` is a generator, and `{other.name}` is not"
    if got.coroutine != want.coroutine:
        made, other = (got, want) if got.coroutine else (want, got)
        return f"`{made.name}` is `async def`, and `{other.name}` is not"
    if comparable(got.ret) != comparable(want.ret) or diverges(want.ret) > diverges(got.ret):
        return f"`{got.name}` returns {show(got.returned)}, not {show(want.returned)}"
    if got.lends != want.lends:
        lending, other = (got, want) if got.lends else (want, got)
        return f"`{lending.name}` lends its result as `borrow[...]`, and `{other.name}` does not"
    return parameter_difference(got, want)


def method_problem(cx: FnCtxt, cls: str, proto: str, name: str) -> str | None:
    want = cx.funcs[f"{proto}.{name}"]
    got = cx.funcs.get(f"{cls}.{name}")
    if got is None:
        return f"`{cls}` has no method `{name}`"
    require_settled(cx, got, got.node)
    return difference(got, want)


def settled_members(cx: FnCtxt, cls: str, proto: str) -> bool:
    names = members(cx.classes[proto].node)
    found = [cx.funcs.get(f"{owner}.{name}") for owner in (cls, proto) for name in names]
    return all(f is not None and not f.unsettled and not unresolved(f) for f in found)


def link_protocols(cx: FnCtxt, node: ast.ClassDef) -> None:
    made = cx.instances.get(node.name)
    if node.name == JSONV.name or (made is not None and any(generic_in(cx, arg) for arg in made.args)):
        return
    for proto in sorted(cx.module.markers.protocols - {node.name}):
        if proto not in cx.classes or not settled_members(cx, node.name, proto):
            continue
        if protocol_problem(cx, ClassT(node.name), proto) is None:
            cx.classes[node.name].protocols.add(proto)


def lacking_beside(got: Func, want: Func) -> list[tuple[str, Param, Mode]]:
    pairs = zip(got.params, want.params, strict=False)
    apart = [(m, t) for m, t in pairs if m.mode is not t.mode and Mode.READ in (m.mode, t.mode)]
    return [(got.name, m, t.mode) if m.mode is Mode.READ else (want.name, t, m.mode) for m, t in apart]


def lacking_contracts(cx: FnCtxt, cls: str, proto: str) -> list[tuple[str, Param, Mode]]:
    names = members(cx.classes[proto].node)
    pairs = [(cx.funcs.get(f"{cls}.{name}"), cx.funcs[f"{proto}.{name}"]) for name in names]
    return [lack for got, want in pairs if got is not None for lack in lacking_beside(got, want)]


def shared_contract(cx: FnCtxt, lacking: list[tuple[str, Param, Mode]]) -> Fix | None:
    fixes = [contract_fix(cx, func, param, mode) for func, param, mode in lacking]
    if not fixes or not all(fix.edits for fix in fixes):
        return None
    edits = tuple(dict.fromkeys(edit for fix in fixes for edit in fix.edits))
    needs = tuple(dict.fromkeys(need for fix in fixes for need in fix.needs))
    return Fix("write the same contract in both", Applicability.SAFE, edits, needs)


def one_result(got: Func, want: Func) -> Type | None:
    held = {t for t in (got.ret, want.ret) if t != NONE}
    inner = {t.inner if isinstance(t, OptT) else t for t in held}
    plain = {type(func.ret) for func in (got, want)}.isdisjoint((CoroT, IterT, AsyncIterT))
    return or_none(inner.pop()) if len(inner) == 1 and got.ret != want.ret and plain else None


def written_alike(cx: FnCtxt, got: Func, want: Func) -> Fix | None:
    result, lacking = one_result(got, want), lacking_beside(got, want)
    if not same_but_contracts(got, want):
        return None
    beside = shared_contract(cx, lacking) if lacking else None
    if result is None or (lacking and beside is None):
        return beside
    changed = [f for f in (got, want) if f.ret != result]
    texts = [(f.node.returns, in_signature(cx.errors, f, result)) for f in changed]
    edits = tuple(replaced(written, text) for written, text in texts if written is not None)
    kept = beside or Fix("", Applicability.SAFE, ())
    text = f"write the same types in both, with the result `{texts[0][1]}`"
    return replace(kept, message=text, edits=(*kept.edits, *edits)) if len(edits) == len(changed) else None


def same_but_contracts(got: Func, want: Func) -> bool:
    types = [[p.type for p in func.params[1:]] for func in (got, want)]
    modes = [{m.mode, t.mode} for m, t in zip(got.params, want.params, strict=False)]
    met = all(len(pair) == 1 or Mode.READ in pair for pair in modes)
    alike = got.ret == want.ret or one_result(got, want) is not None
    return types[0] == types[1] and met and alike and got.lends == want.lends


def callback_fix(cx: FnCtxt, proto: str | None) -> Fix | None:
    called = None if proto is None else cx.funcs.get(f"{proto}.__call__")
    if proto is None or called is None or proto not in cx.module.markers.protocols:
        return None
    taken = [p for p in called.params[1:] if p.kind is ParamKind.POSITIONAL and p.mode is Mode.READ]
    if list(members(cx.classes[proto].node)) != ["__call__"] or len(taken) != len(called.params) - 1:
        return help_only(f"`{proto}` stands for objects with `__call__`; take a `Callable[...]` for a function")
    text = f"{proto} = Callable[[{', '.join(show(p.type) for p in taken)}], {show(called.ret)}]"
    edits = (replaced(cx.classes[proto].node, text),)
    needs = (("collections.abc", "Callable"),)
    return Fix(f"write the type of the function in place of the protocol: `{text}`", Applicability.UNSAFE, edits, needs)


def fitting_help(cx: FnCtxt, cls: str, proto: str) -> Fix:
    listed = help_only(f"give `{cls}` each method and field that `{proto}` lists, with the same types")
    return (shared_contract(cx, lacking_contracts(cx, cls, proto)) if cls in cx.classes else None) or listed


def require_fit(cx: FnCtxt, e: ast.expr, t: ClassT | DynT, proto: str) -> None:
    if t.name in cx.classes and proto in cx.classes[t.name].protocols:
        return
    problem = protocol_problem(cx, t, proto)
    if problem is not None:
        message = f"`{show(t)}` does not fit the protocol `{proto}`: {problem}"
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, message, fitting_help(cx, t.name, proto))


def recorded_cast(cx: FnCtxt, e: ast.expr, t: ClassT | DynT, target: DynT) -> bool:
    known = cx.known.get(e)
    if known is not None and target.name in lineage(cx, known) and below(cx, t.name, target.name):
        cx.downcasts.setdefault((t.name, target.name), e)
        return True
    if target.name in cx.module.markers.protocols and t != JSONV:
        require_fit(cx, e, t, target.name)
    elif target.name in lineage(cx, t.name):
        conform(cx, e, t.name, target.name)
    else:
        return False
    if isinstance(t, DynT):
        cx.upcasts.setdefault((t.name, target.name), e)
    else:
        cx.boxings.add((t.name, target.name))
    return True


def bounded_as(cx: FnCtxt, t: ParamT, target: DynT) -> Type:
    known = target.name in cx.module.markers.protocols
    return target if known and protocol_problem(cx, t, target.name) is None else t


def stand_in(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
    target = present(expected)
    if isinstance(t, ClassT) and isinstance(target, ClassT) and target.name in ancestor_classes(cx, t.name):
        raise error_at(
            e,
            Code.SUBCLASS_AS_BASE,
            f"`{t.name}` inherits from `{target.name}` but does not stand in for it",
            help_only(f"take `{t.name}` here, or build `{target.name}` from the fields it needs"),
        )
    pair = recast(t, target)
    if pair is None:
        return t
    source, base = pair
    if isinstance(source, ParamT):
        return bounded_as(cx, source, base)
    if not recorded_cast(cx, e, source, base):
        return t
    if isinstance(expected, OptT) and use is Mode.READ and gives_place(cx, e):
        cx.views[e] = expected
    elif use is not Mode.OWN and not isinstance(expected, OptT):
        cx.views[e] = base
    else:
        cx.boxes[e] = base
    return base


def conform(cx: FnCtxt, e: ast.expr, name: str, base: str) -> None:
    fields = cx.classes[name].fields
    for field, t in cx.classes[base].fields.items():
        if field not in fields:
            problem = f"it has no field `{field}`"
        elif fields[field] != t:
            problem = f"its field `{field}` is {show(fields[field])}, not {show(t)}"
        else:
            continue
        raise error_at(
            e, Code.SUBCLASS_AS_BASE, f"`{name}` cannot stand in for `{base}`: {problem}", help_only(STANDS_IN)
        )


def virtual_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute, callee: Func, recv: DynT) -> None:
    if callee.params[0].mode is Mode.OWN:
        raise error_at(
            f,
            Code.INVALID_CALL,
            f"`{f.attr}` takes its object as `own`, which a `{recv.name}` that may hold any subclass cannot give",
            help_only(f"take `self` as read or inout in `{callee.name}`"),
        )
    cx.virtual.setdefault((recv.name, f.attr), e)


def dispatched(cx: FnCtxt) -> list[Func]:
    names = [f"{x}.{m}" for (base, m) in cx.virtual for x in sorted(conforming(cx, base) | {base})]
    return [cx.funcs[n] for n in dict.fromkeys(names) if n in cx.funcs and n not in cx.checked]


def check_upcasts(cx: FnCtxt, held: dict[str, set[str]]) -> None:
    protocols = cx.module.markers.protocols
    for (source, target), node in cx.upcasts.items():
        for name in sorted(held.get(source, set())) if target in protocols else []:
            problem = protocol_problem(cx, ClassT(name), target)
            if problem is not None:
                message = f"`{name}` cannot stand in for `{target}`: {problem}"
                raise error_at(node, Code.SUBCLASS_AS_BASE, message, fitting_help(cx, name, target))


def why_unshown(cx: FnCtxt, name: str) -> tuple[str, str]:
    if cx.classes[name].by_fields:
        return "is made by a `@dataclass(eq=False)`, which writes no `==`", "remove `eq=False`, or write `__eq__` in"
    if nearest_dataclass(cx.classes, name) is None:
        return "has no `@dataclass`, so CPython prints its address and compares it by identity", "add `@dataclass` to"
    how = "but its `__init__` sets the fields of its base in another order or not all of them"
    return f"has no `@dataclass` of its own, {how}", "call `super().__init__(...)` first in the `__init__` of"


def check_shown(cx: FnCtxt) -> None:
    for (base, kind), node in cx.shown_dyn.items():
        plain = sorted(n for n in conforming(cx, base) if not shown_by_class(cx.funcs, cx.classes, n, kind))
        if plain:
            why, fix = why_unshown(cx, plain[0])
            raise error_at(
                node,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{base}` here may hold a `{plain[0]}`, which {why}",
                help_only(f"{fix} `{plain[0]}`"),
            )


def undecided_types(func: Func) -> bool:
    return unresolved(func) or any(map(has_error, [func.returned, *(p.type for p in func.params)]))


def check_named_methods(cx: FnCtxt) -> None:
    for node, (owner, m, taken) in cx.named_methods.items():
        named = cx.funcs[f"{owner}.{m}"]
        others = [
            name
            for name in sorted({taken, *conforming(cx, taken)})
            if (got := cx.funcs.get(f"{name}.{m}")) is not None
            and owner in lineage(cx, name)
            and span_of(got.node) != span_of(named.node)
        ]
        with cx.errors.within():
            for other in others[:1]:
                message = (
                    f"`{owner}.{m}` is not a value where it may take a `{other}`, whose own `{m}` CPython would not run"
                )
                advice = f"write a lambda that calls `{m}` on the object, to run the method of its own class"
                raise error_at(node, Code.INVALID_CALL, message, help_only(advice))


def check_held(cx: FnCtxt) -> None:
    for (base, _), check in cx.held_checks.items():
        with cx.errors.within():
            for name in sorted(conforming(cx, base)):
                check(name)


def check_dispatch(cx: FnCtxt) -> None:
    held = holders(cx)
    for (base, cls), node in cx.downcasts.items():
        for name in sorted(held.get(base, set())):
            if cls in lineage(cx, name):
                conform(cx, node, name, cls)
    check_upcasts(cx, held)
    for (base, m), call in cx.virtual.items():
        want = cx.funcs[f"{base}.{m}"]
        for name in sorted(conforming(cx, base)):
            got = cx.funcs.get(f"{name}.{m}")
            if got is not None and not got.stands_for(want) and not any(map(undecided_types, (got, want))):
                note = Note(span_of(got.node), f"`{name}.{m}` is declared here")
                message = (
                    f"`{name}.{m}` takes or returns other types than `{base}.{m}`, "
                    f"so a call on `{base}` cannot reach it"
                )
                raise error_in(span_of(call), Code.SUBCLASS_AS_BASE, message, (note,), written_alike(cx, got, want))
    check_shown(cx)
    check_held(cx)
    check_named_methods(cx)
