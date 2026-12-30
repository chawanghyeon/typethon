import dataclasses

from typethon.middle.types import Fields, Kind, immutable, is_copy
from typethon.mir.body import (
    Aggregate,
    Assign,
    Body,
    Call,
    Copy,
    Drop,
    Local,
    LocalDecl,
    Move,
    Operand,
    Place,
    Ref,
    Statement,
    Use,
    is_reference,
    movable,
    moves_part,
    moves_whole,
    place_type,
)
from typethon.mir.dataflow import Liveness, solve, states_after


def taken_first(body: Body, place: Place, fields: Fields) -> Place | None:
    parts = [Place(place.local, place.projection[:k]) for k in range(len(place.projection), 0, -1)]
    return next((part for part in parts if moves_whole(body, part) or moves_part(body, part, fields)), None)


class ImplicitCopies:
    def __init__(self, body: Body, fields: Fields) -> None:
        self.body = body
        self.fields = fields
        self.analysis = Liveness(set(range(len(body.locals))))
        self.live = solve(body, self.analysis)
        self.lenders = {
            s.place.local: s.rvalue.place.local
            for block in body.blocks
            for s in block.statements
            if isinstance(s, Assign) and isinstance(s.rvalue, Ref) and not s.place.projection
        }

    def lent(self, local: Local, live: frozenset[Local]) -> bool:
        return any(self.root(holder) == local for holder in live if holder in self.lenders)

    def root(self, holder: Local) -> Local:
        seen = {holder}
        while holder in self.lenders and self.lenders[holder] not in seen:
            holder = self.lenders[holder]
            seen.add(holder)
        return holder

    def operand(self, op: Operand, live: frozenset[Local]) -> Operand:
        if not isinstance(op, Move) or is_reference(self.body, op.place):
            return op
        t = place_type(self.body, op.place, self.fields)
        if is_copy(t) or not immutable(t):
            return op
        local = op.place.local
        reused = moves_whole(self.body, op.place) and (local in live or self.lent(local, live))
        shared = self.body.locals[local].kind in (Kind.GLOBAL, Kind.CAUGHT)
        return Copy(op.place) if reused or shared or not movable(self.body, op.place) else op

    def statement(self, stmt: Statement, live: frozenset[Local]) -> Statement:
        rv = stmt.rvalue if isinstance(stmt, Assign) else None
        if isinstance(rv, Use):
            operand = self.operand(rv.operand, live)
            return stmt if operand is rv.operand else dataclasses.replace(stmt, rvalue=Use(operand))
        if not isinstance(rv, Aggregate) or (operands := self.operands(rv.operands, live)) is None:
            return stmt
        return dataclasses.replace(stmt, rvalue=dataclasses.replace(rv, operands=operands))

    def taken_apart(self, stmt: Statement, live: frozenset[Local]) -> list[Statement]:
        rv = stmt.rvalue if isinstance(stmt, Assign) else None
        op = rv.operand if isinstance(rv, Use) else None
        if not isinstance(stmt, Assign) or not isinstance(op, Move):
            return [stmt]
        place, decl = op.place, self.body.locals[op.place.local]
        owned = decl.ref is None and decl.kind in (Kind.LOCAL, Kind.OWN)
        if not owned or place.local in live or self.lent(place.local, live):
            return [stmt]
        made, known = list[Statement](), len(self.body.locals)
        while (first := taken_first(self.body, place, self.fields)) not in (None, place):
            assert first is not None
            held = LocalDecl(place_type(self.body, first, self.fields), Kind.LOCAL, decl.named_by)
            self.body.locals.append(held)
            made.append(Assign(Place(len(self.body.locals) - 1), Use(Move(first)), stmt.span))
            place = Place(len(self.body.locals) - 1, place.projection[len(first.projection) :])
        if first is None:
            del self.body.locals[known:]
            return [stmt]
        ended = [Drop(Place(local), stmt.span) for local in reversed(range(known, len(self.body.locals)))]
        return [*made, dataclasses.replace(stmt, rvalue=Use(Move(place))), *ended]

    def operands(self, given: tuple[Operand, ...], live: frozenset[Local]) -> tuple[Operand, ...] | None:
        found = tuple(self.operand(op, live) for op in given)
        return None if all(new is old for new, old in zip(found, given, strict=True)) else found

    def run(self) -> None:
        for b, block in enumerate(self.body.blocks):
            *live, end = states_after(self.body, self.analysis, self.live, b)
            pairs = [(self.statement(s, after), after) for s, after in zip(block.statements, live, strict=True)]
            block.statements = [part for s, after in pairs for part in self.taken_apart(s, after)]
            term = block.terminator
            args = self.operands(term.args, end) if isinstance(term, Call) else None
            if args is not None:
                block.terminator = dataclasses.replace(term, args=args)


def implicit_copies(bodies: list[Body], fields: Fields) -> None:
    for body in bodies:
        ImplicitCopies(body, fields).run()
