from dataclasses import dataclass

from typethon.middle.types import ClassT, ClosureT, DynT, Fields, FnT, IterT, holds_loans, immutable, parted
from typethon.mir.body import (
    BasicBlock,
    Body,
    Copy,
    Delete,
    Deref,
    Downcast,
    Field,
    Index,
    Keep,
    Local,
    LocalDecl,
    Move,
    Place,
    Projection,
    RefKind,
    Statement,
    Terminator,
    borrow_of,
    node_operands,
    project_type,
)
from typethon.syntax.astutil import source_text

Lent = dict[Local, list[Place]]


@dataclass(frozen=True)
class Loan:
    id: int
    place: Place
    kind: RefKind
    holder: Local
    call: int | None
    keepers: tuple[Local, ...] = ()

    @property
    def two_phase(self) -> bool:
        return self.kind is RefKind.MUT and self.call is not None


def storage(place: Place) -> list[Projection]:
    return [p for p in place.projection if not isinstance(p, Downcast)]


def overlaps(a: Place, b: Place) -> bool:
    if a.local != b.local:
        return False
    for x, y in zip(storage(a), storage(b), strict=False):
        if isinstance(x, Index) and isinstance(y, Index):
            continue
        if x != y:
            return False
    return True


def through_reference(written: Place, loan: Place) -> bool:
    depth = len(written.projection)
    return len(loan.projection) > depth and isinstance(loan.projection[depth], Deref)


def nested(outer: Place, inner: Place) -> bool:
    return outer.local == inner.local and inner.projection[: len(outer.projection)] == outer.projection


def contains(outer: Place, inner: Place) -> bool:
    return overlaps(outer, inner) and len(storage(outer)) <= len(storage(inner))


def inside_item(place: Place, items: Place) -> bool:
    return any(isinstance(step, Index) for step in storage(place)[len(storage(items)) :][:1])


def place_text(body: Body, place: Place, fields: Fields) -> str:
    ty = body.locals[place.local].ty
    text = body.locals[place.local].text
    for proj in place.projection:
        if isinstance(proj, Index):
            index = body.locals[proj.local]
            text = f"{text}[{index.text}]" if index.element is None else source_text(index.element)
        elif parted(ty) and isinstance(proj, Field):
            text += f"[{proj.name}]"
        elif isinstance(ty, ClassT | DynT) and isinstance(proj, Field):
            text += f".{proj.name}"
        ty = project_type(ty, proj, fields)
    return text


def carries(decl: LocalDecl) -> bool:
    return decl.ref is not None or decl.shallow or holds_loans(decl.ty)


def lent_places(decls: list[LocalDecl], node: Statement | Terminator, changing: bool) -> list[Place]:
    if isinstance(node, Keep):
        return [] if changing else [node.place]
    borrowed = borrow_of(node)
    if borrowed is not None:
        handed = isinstance(decls[borrowed.place.local].ty, ClosureT | FnT)
        return [borrowed.place] if handed or borrowed.kind is RefKind.MUT or not changing else []
    given = [op.place for op in node_operands(node) if isinstance(op, Copy | Move)]
    return [place for place in given if carries(decls[place.local])]


def lenders(decls: list[LocalDecl], blocks: list[BasicBlock], changing: bool = False) -> Lent:
    found: Lent = {}
    for block in blocks:
        for node in [*block.statements, block.terminator]:
            holder = node.holder if isinstance(node, Keep) else node.defined
            if holder is not None and carries(decls[holder]):
                found.setdefault(holder, []).extend(lent_places(decls, node, changing))
    return found


def held_by_names(body: Body) -> set[Local]:
    ending = {s.place.local for block in body.blocks for s in block.statements if isinstance(s, Delete) and s.hidden}
    lent = lenders(body.locals, body.blocks) if ending else {}
    named = [i for i in lent if (body.locals[i].name or "").isidentifier() and not immutable(body.locals[i].ty)]
    return ending & {source for i in named for source in reached_from(i, lent) - {i}}


def reached_from(start: Local, lent: Lent) -> set[Local]:
    found, pending = {start}, [start]
    while pending:
        reached = {place.local for place in lent.get(pending.pop(), [])} - found
        found |= reached
        pending += reached
    return found


def release_order(order: list[Local], decls: list[LocalDecl], blocks: list[BasicBlock]) -> list[Local]:
    iterators = [local for local in order if isinstance(decls[local].ty, IterT)]
    if not iterators:
        return order
    lent = lenders(decls, blocks)
    holders: dict[Local, set[Local]] = {local: set() for local in order}
    for iterator in iterators:
        for source in reached_from(iterator, lent) - {iterator}:
            holders.setdefault(source, set()).add(iterator)
    left, waiting, out = set(order), [], []
    for local in order:
        waiting.append(local)
        while (ready := next((w for w in waiting if holders[w].isdisjoint(left)), None)) is not None:
            waiting.remove(ready)
            left.discard(ready)
            out.append(ready)
    return [*out, *sorted(waiting, key=lambda local: local not in iterators)]
