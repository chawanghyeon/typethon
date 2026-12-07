import dataclasses

from typethon.dataflow import Liveness, solve, states_after
from typethon.mir import (
    Aggregate,
    Assign,
    Body,
    Call,
    Copy,
    Local,
    Move,
    Operand,
    Statement,
    Use,
    is_reference,
    movable,
    moves_whole,
    place_type,
)
from typethon.types import Fields, immutable, is_copy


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
