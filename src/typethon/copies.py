from typethon.mir import (
    Assign,
    BlockId,
    Body,
    Call,
    Drop,
    Field,
    Local,
    Place,
    Statement,
    Terminator,
    node_places,
)
from typethon.types import Kind, OptT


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
    if isinstance(stmt, Drop) and not stmt.place.projection:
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
