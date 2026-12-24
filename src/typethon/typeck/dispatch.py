import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Note, error_at, error_in, help_only, span_of
from typethon.middle.program import DerivedFn, Func
from typethon.middle.special import shown_by_class
from typethon.middle.types import (
    NONE,
    REBASED,
    WIDENED,
    ClassT,
    DynT,
    LitT,
    Mode,
    NewT,
    OpaqueT,
    OptT,
    Type,
    UnionT,
    immutable,
    json_shaped,
    present,
    show,
    wrapped_by,
)
from typethon.syntax.expressions import leaves
from typethon.typeck.lineage import ancestor_classes, conforming, holders, holds, lineage, unresolved
from typethon.typeck.narrowing import held_members
from typethon.typeck.places import is_variable_place
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import variable

STANDS_IN = "a subclass object stands in for its base only with each of the base's fields at the same type"


def recast(t: Type, target: Type | None) -> tuple[ClassT | DynT, DynT] | None:
    if isinstance(target, DynT) and isinstance(t, ClassT | DynT) and t != target:
        return t, target
    return None


def picks_member(t: Type, expected: Type | None) -> bool:
    from_union = isinstance(expected, OptT) and isinstance(present(t), UnionT)
    return from_union or (isinstance(present(expected), UnionT) and isinstance(t, OptT | UnionT))


def widened(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
    target = present(expected)
    if use is Mode.INOUT or expected is None or target is None or not picks_member(t, expected):
        return None
    members = target.members if isinstance(target, UnionT) else (target,)
    held, taken = held_members(cx, e, t), [*members, *([NONE] if isinstance(expected, OptT) else [])]
    refined = any(isinstance(m, LitT | NewT) for m in members)
    if t == expected or wrapped_by(t, expected) or refined or any(m not in taken for m in held):
        return None
    lasting = any(
        is_variable_place(cx, part) or part in cx.lookups or isinstance(part, ast.NamedExpr) for part in leaves(e)
    )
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
    t, target = pair
    known = cx.known.get(e)
    lowered = known is not None and target.name in lineage(cx, known) and t.name in ancestor_classes(cx, target.name)
    if lowered:
        cx.downcasts.setdefault((t.name, target.name), e)
    elif target.name not in lineage(cx, t.name):
        return t
    elif isinstance(t, DynT):
        conform(cx, e, t.name, target.name)
        cx.upcasts.add((t.name, target.name))
    else:
        conform(cx, e, t.name, target.name)
        cx.boxings.add((t.name, target.name))
    if isinstance(expected, OptT) and use is Mode.READ and is_variable_place(cx, e):
        cx.views[e] = expected
    elif use is not Mode.OWN and not isinstance(expected, OptT):
        cx.views[e] = target
    else:
        cx.boxes[e] = target
    return target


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


def check_dispatch(cx: FnCtxt) -> None:
    held = holders(cx)
    for (base, cls), node in cx.downcasts.items():
        for name in sorted(held.get(base, set())):
            if cls in lineage(cx, name):
                conform(cx, node, name, cls)
    for (base, m), call in cx.virtual.items():
        want = cx.funcs[f"{base}.{m}"]
        for name in sorted(conforming(cx, base)):
            got = cx.funcs.get(f"{name}.{m}")
            if got is not None and not got.stands_for(want) and not (unresolved(got) or unresolved(want)):
                note = Note(span_of(got.node), f"`{name}.{m}` is declared here")
                message = (
                    f"`{name}.{m}` takes or returns other types than `{base}.{m}`, "
                    f"so a call on `{base}` cannot reach it"
                )
                raise error_in(span_of(call), Code.SUBCLASS_AS_BASE, message, (note,))
    for (base, kind), node in cx.shown_dyn.items():
        plain = sorted(n for n in conforming(cx, base) if not shown_by_class(cx.funcs, cx.classes, n, kind))
        if plain:
            raise error_at(
                node,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{base}` here may hold a `{plain[0]}`, which has no `@dataclass` of its own, "
                "so CPython shows and compares only the fields it inherits",
                help_only(f"add `@dataclass` to `{plain[0]}`"),
            )
