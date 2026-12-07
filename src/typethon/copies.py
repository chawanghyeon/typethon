import dataclasses

from typethon.dataflow import solve, states_after
from typethon.mir import (
    Aggregate,
    Assign,
    BlockId,
    Body,
    Call,
    Copy,
    Delete,
    Drop,
    Field,
    Local,
    Move,
    Operand,
    Place,
    Statement,
    Terminator,
    Use,
    is_reference,
    node_places,
    place_type,
)
from typethon.types import Fields, Kind, OptT, immutable, is_copy


def moves_whole(body: Body, place: Place) -> bool:
    if not place.projection:
        return True
    return place.projection == (Field("val"),) and isinstance(body.locals[place.local].ty, OptT)


def movable(body: Body, place: Place) -> bool:
    decl = body.locals[place.local]
    temporary = decl.kind is Kind.TEMP and decl.ref is None
    return moves_whole(body, place) or (temporary and all(isinstance(p, Field) for p in place.projection))


def whole(place: Place) -> Local | None:
    return place.local if not place.projection else None


def defined(stmt: Statement | Terminator) -> Local | None:
    if isinstance(stmt, Assign):
        return whole(stmt.place)
    if isinstance(stmt, Call) and stmt.destination is not None:
        return whole(stmt.destination)
    return None


def statement_uses(stmt: Statement | Terminator) -> list[Local]:
    if isinstance(stmt, Drop | Delete) and not stmt.place.projection:
        return []
    places, target = node_places(stmt)
    used = [local for p in places for local in p.locals()]
    if target is not None:
        used += target.locals() if target.projection else []
    return used


class Liveness:
    backward = True

    def __init__(self, tracked: set[Local]) -> None:
        self.tracked = tracked

    def bottom(self) -> frozenset[Local]:
        return frozenset()

    def boundary(self) -> frozenset[Local]:
        return frozenset()

    def join(self, a: frozenset[Local], b: frozenset[Local]) -> frozenset[Local]:
        return a | b

    def transfer(self, state: frozenset[Local], node: Statement | Terminator) -> frozenset[Local]:
        local = defined(node)
        if local is not None:
            state = state - {local}
        return state | (set(statement_uses(node)) & self.tracked)

    def unwind(self, state: frozenset[Local], node: Terminator, cleanup: BlockId) -> frozenset[Local]:
        return self.transfer(state, node)


class ImplicitCopies:
    def __init__(self, body: Body, fields: Fields) -> None:
        self.body = body
        self.fields = fields
        self.analysis = Liveness(set(range(len(body.locals))))
        self.live = solve(body, self.analysis)

    def operand(self, op: Operand, live: frozenset[Local]) -> Operand:
        if not isinstance(op, Move) or is_reference(self.body, op.place):
            return op
        t = place_type(self.body, op.place, self.fields)
        if is_copy(t) or not immutable(t):
            return op
        reused = moves_whole(self.body, op.place) and op.place.local in live
        return Copy(op.place) if reused or not movable(self.body, op.place) else op

    def statement(self, stmt: Statement, live: frozenset[Local]) -> Statement:
        rv = stmt.rvalue if isinstance(stmt, Assign) else None
        if isinstance(rv, Use):
            return dataclasses.replace(stmt, rvalue=Use(self.operand(rv.operand, live)))
        if isinstance(rv, Aggregate):
            operands = tuple(self.operand(op, live) for op in rv.operands)
            return dataclasses.replace(stmt, rvalue=dataclasses.replace(rv, operands=operands))
        return stmt

    def run(self) -> None:
        for b, block in enumerate(self.body.blocks):
            *live, end = states_after(self.body, self.analysis, self.live, b)
            block.statements = [self.statement(s, after) for s, after in zip(block.statements, live, strict=True)]
            term = block.terminator
            if isinstance(term, Call):
                block.terminator = dataclasses.replace(term, args=tuple(self.operand(op, end) for op in term.args))


def implicit_copies(bodies: list[Body], fields: Fields) -> None:
    for body in bodies:
        ImplicitCopies(body, fields).run()
