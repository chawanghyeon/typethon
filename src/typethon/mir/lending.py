from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from typethon.diagnostics.errors import Span
from typethon.middle.program import Func, Intrinsic, Program
from typethon.middle.special import family, reached_types
from typethon.middle.types import (
    ClassT,
    DynT,
    Mode,
    OptT,
    Type,
    UnionT,
    holds_loans,
    immutable,
    members_of,
    required_type,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    Body,
    Copy,
    Keep,
    Move,
    Node,
    Operand,
    Ref,
    RefKind,
    Rvalue,
    Use,
    assigns,
    borrow_of,
    node_operands,
    nodes,
    rvalue_operands,
)


@dataclass
class Roots:
    params: set[int] = field(default_factory=set)
    names: set[str] = field(default_factory=set)
    lent: dict[str, Span] = field(default_factory=dict)

    def joined(self, other: "Roots") -> "Roots":
        return Roots(self.params | other.params, self.names | other.names, {**other.lent, **self.lent})


def lending_params(prog: Program) -> dict[str, Roots]:
    made = {name: func for name, func in prog.funcs.items() if isinstance(func.ret, ClassT) and holds_loans(func.ret)}
    return {name: Roots({i for i, p in enumerate(func.params) if not immutable(p.type)}) for name, func in made.items()}


def lent_by_signature(prog: Program, func: Func, values: dict[str, Type]) -> Roots:
    if not func.borrows:
        return Roots()
    wanted = members_of(required_type(func.returned))
    names = {name for t in wanted if isinstance(t, ClassT | DynT) for name in family(prog.classes, t)}

    def holds(held: Type) -> bool:
        parts = list(reached_types(prog.classes, held))
        return any(t in wanted or (isinstance(t, ClassT) and t.name in names) for t in parts)

    changing = [(i, p) for i, p in enumerate(func.params) if p.mode is not Mode.OWN and not immutable(p.type)]
    return Roots({i for i, p in changing if holds(p.type)}, {name for name, t in values.items() if holds(t)})


@dataclass(frozen=True)
class LentChange:
    span: Span
    lent: dict[str, Span]


COPIED_FROM = {
    Intrinsic.LIST_VIEW: slice(0, 1),
    Intrinsic.LIST_VIEW_TAKE: slice(0, 1),
    Intrinsic.ENTRIES_VIEW: slice(0, 1),
    Intrinsic.SORTED_BY: slice(1, 2),
}


def lent_pair(node: Node) -> tuple[int, int] | None:
    if isinstance(node, Keep):
        return node.holder, node.place.local
    rv = borrow_of(node)
    return (node.place.local, rv.place.local) if rv is not None and isinstance(node, Assign) else None


def handed_on(body: Body, lent: Iterable[int]) -> set[int]:
    found = set(lent)
    pairs = [pair for node in nodes(body) if (pair := lent_pair(node)) is not None]
    while grown := {holder for holder, source in pairs if source in found} - found:
        found |= grown
    return found


def reaching_result(body: Body, given: Callable[[Assign], set[int]]) -> set[int]:
    found, size = {0}, 0
    while size < len(found):
        size = len(found)
        for s in assigns(body):
            if s.place.local in found and not s.place.projection:
                found |= given(s)
    return found


def passes_on(rv: Rvalue) -> bool:
    return isinstance(rv, Use) or (isinstance(rv, Aggregate) and isinstance(rv.ty, OptT))


def results(body: Body) -> set[int]:
    def moved(s: Assign) -> set[int]:
        places = [op.place for op in rvalue_operands(s.rvalue) if isinstance(op, Move) and passes_on(s.rvalue)]
        return {place.local for place in places if not place.projection}

    return reaching_result(body, moved)


def lent_on(body: Body) -> set[int]:
    if body.locals[0].ref is None:
        return set()
    found = reaching_result(body, lambda s: {s.rvalue.place.local} if isinstance(s.rvalue, Ref) else set())
    return {local for local in found if local == 0 or body.locals[local].ref is not None}


def kept_whole(s: Assign) -> bool:
    wrapped = isinstance(s.rvalue, Aggregate) and isinstance(s.rvalue.ty, OptT | UnionT)
    return not s.place.projection and (wrapped or isinstance(s.rvalue, Use))


def taken_whole(body: Body) -> list[tuple[int, Move]]:
    return [
        (s.place.local, op) for s in assigns(body) if kept_whole(s) for op in node_operands(s) if isinstance(op, Move)
    ]


def moved_into(body: Body, held: list[int]) -> list[int]:
    found, taken = [*held], taken_whole(body)
    for owner in found:
        found += [local for local, op in taken if op.place.local == owner and local not in found]
    return found


def given_on(body: Body, at: Span) -> list[int]:
    return moved_into(body, [local for local, op in taken_whole(body) if op.span == at])


def changes_given(body: Body, local: int) -> bool:
    return any(changes(body, held) for held in moved_into(body, [local]))


def changes(body: Body, local: int) -> bool:
    lent, pending, seen = lent_on(body), [local], {0} - {local}
    while pending:
        held = pending.pop()
        seen.add(held)
        for s in assigns(body):
            if s.place.local == held and s.place.projection:
                return True
            if isinstance(s.rvalue, Ref) and s.rvalue.kind is RefKind.MUT and s.rvalue.place.local == held:
                if s.place.local not in lent:
                    return True
                pending += [s.place.local] if s.place.local not in seen else []
    return False


def places_in(operands: Iterable[Operand]) -> list[int]:
    return [op.place.local for op in operands if isinstance(op, Copy | Move)]
