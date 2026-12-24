from collections.abc import Callable
from dataclasses import dataclass

from typethon.codegen.c_names import printed_name, shown_apart
from typethon.middle.program import DerivedFn, Program
from typethon.middle.types import (
    BoxFnT,
    ClosureT,
    CoroT,
    DictT,
    FnT,
    FrozenSetT,
    IterT,
    ListT,
    OpaqueT,
    OptT,
    SetT,
    TaskT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    dict_fields,
    held_function,
    is_record,
)
from typethon.mir.body import Body, Call


def contained(t: Type) -> list[Type]:
    if isinstance(t, DictT):
        return list(dict_fields(t).values())
    return [ListT(t.elem)] if isinstance(t, SetT | VarTupleT) else components(held_function(t))


def mentioned(t: Type) -> list[Type]:
    if isinstance(t, ClosureT):
        return [t.sig]
    if isinstance(t, FnT):
        return [*t.params, t.ret]
    if isinstance(t, CoroT):
        return [t.result, *t.parts]
    if isinstance(t, TaskT):
        return [t.result]
    return [t.item, t.result] if isinstance(t, IterT) else contained(t)


@dataclass
class Containers:
    lists: list[ListT]
    dicts: list[DictT]
    sets: list[SetT]
    opts: list[OptT]
    tuples: list[TupleT]
    unions: list[UnionT]
    fns: list[BoxFnT]
    records: list[OpaqueT]
    apart: list[Type]


def as_stored(named: list[Type]) -> list[Type]:
    plain = {t: t for t in named if not shown_apart(t)}
    return [plain.get(t, t) for t in dict.fromkeys(named)]


def used_types(prog: Program, bodies: list[Body], parts: Callable[[Type], list[Type]]) -> list[Type]:
    return as_stored(named_types(prog, bodies, parts))


def named_types(prog: Program, bodies: list[Body], parts: Callable[[Type], list[Type]]) -> list[Type]:
    seen: dict[str | Type, Type] = {}

    def add(t: Type) -> None:
        key = printed_name(t) if shown_apart(t) else t
        if key in seen:
            return
        if isinstance(t, FrozenSetT):
            add(SetT(t.elem))
        for inner in parts(t):
            add(inner)
        seen[key] = t

    fields = [t for c in prog.classes.values() for t in c.fields.values()]
    ends = [block.terminator for body in bodies for block in body.blocks]
    named = [t for end in ends if isinstance(end, Call) and isinstance(end.callee, DerivedFn) for t in end.callee.types]
    for t in [*fields, *(decl.ty for body in bodies for decl in body.locals), *named]:
        add(t)
    return list(seen.values())


def collect_containers(prog: Program, bodies: list[Body]) -> Containers:
    named = named_types(prog, bodies, contained)
    seen = as_stored(named)
    return Containers(
        [t for t in seen if isinstance(t, ListT)],
        [t for t in seen if isinstance(t, DictT)],
        [t for t in seen if isinstance(t, SetT)],
        [t for t in seen if isinstance(t, OptT)],
        [t for t in seen if isinstance(t, TupleT)],
        [t for t in seen if isinstance(t, UnionT)],
        [t for t in seen if isinstance(t, BoxFnT)],
        [t for t in seen if is_record(t)],
        [t for t in named if shown_apart(t)],
    )
