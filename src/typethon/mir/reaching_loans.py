from collections.abc import Callable
from dataclasses import dataclass

from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import FnDef
from typethon.mir.body import (
    Assign,
    Await,
    BlockId,
    Call,
    Copy,
    Deref,
    Drop,
    Local,
    Move,
    Node,
    Operand,
    Place,
    Statement,
    Terminator,
    node_operands,
)
from typethon.mir.lending import Roots
from typethon.mir.loans import Loan

Kept = frozenset[tuple[int, Local]]
COUNTED_FUTURES = (Intrinsic.JOIN_OF, Intrinsic.GATHER_LIST)


@dataclass
class Keeping:
    iterators: set[Local]
    results: set[Local]
    activated: dict[int, int]
    resting: dict[int, int]
    waiting: set[Local]
    roots: dict[str, Roots]
    views: set[Local]
    taken_apart: set[tuple[int, Local]]
    closing: set[Local]
    through: dict[Local | None, set[int]]
    counted: set[int]


def let_go(node: Node) -> set[Local]:
    if isinstance(node, Drop):
        return set() if node.place.projection else {node.place.local}
    return {op.place.local for op in node_operands(node) if isinstance(op, Move) and not op.place.projection}


def only(state: Kept, stays: Callable[[tuple[int, Local]], bool]) -> Kept:
    left = [pair for pair in state if not stays(pair)]
    return state.difference(left) if left else state


class ReachingLoans:
    backward = False

    def __init__(
        self,
        loans: dict[int, list[Loan]],
        live_after: dict[int, frozenset[Local]],
        live_in: list[frozenset[Local]],
        keeping: Keeping,
    ) -> None:
        self.iterators, self.keepers = keeping.iterators, keeping.iterators | keeping.results
        self.activated, self.roots, self.views = keeping.activated, keeping.roots, keeping.views
        self.taken_apart, self.closing = keeping.taken_apart, keeping.closing
        self.resting, self.waiting = keeping.resting, keeping.waiting
        self.through, self.counted = keeping.through, keeping.counted
        self.loans = loans
        self.live_after = live_after
        self.live_in = live_in

    def iterator(self, place: Place) -> bool:
        return place.local in self.views or (not place.projection and place.local in self.iterators)

    def kept(self, node: Statement | Terminator) -> tuple[Operand, ...]:
        operands = node_operands(node)
        if isinstance(node, Call) and node.callee in COUNTED_FUTURES:
            return ()
        if id(node) in self.counted:
            return operands[1:]
        if isinstance(node, Call) and node.callee is Intrinsic.SORTED_BY:
            return operands[1:2]
        roots = self.roots.get(node.callee.name) if isinstance(node, Call) and isinstance(node.callee, FnDef) else None
        return operands if roots is None else tuple(op for i, op in enumerate(operands) if i in roots.params)

    def captured(self, state: Kept, node: Statement | Terminator) -> set[tuple[int, Local]]:
        made = node.written
        if (
            made is None
            or made.projection
            or made.local not in self.keepers
            or not isinstance(node, Call | Await | Assign)
        ):
            return set()
        lent = {
            op.place.local
            for op in self.kept(node)
            if isinstance(op, Copy | Move) and (not op.place.projection or op.place.local in self.views)
        }
        after = self.resting if made.local in self.waiting else self.activated
        return {
            (after.get(held, held), made.local)
            for held, keeper in state
            if keeper in lent and not self.copies(held, made.local)
        }

    def copies(self, held: int, holder: Local) -> bool:
        return (held, holder) in self.taken_apart

    def bottom(self) -> Kept:
        return frozenset()

    def boundary(self) -> Kept:
        return frozenset()

    def join(self, a: Kept, b: Kept) -> Kept:
        return a | b

    def transfer(self, state: Kept, node: Statement | Terminator) -> Kept:
        left = self.through.get(node.defined)
        carried = self.carried(state, node)
        return carried if left is None else only(carried, lambda pair: pair[0] not in left)

    def carried(self, state: Kept, node: Statement | Terminator) -> Kept:
        loans = self.loans.get(id(node), [])
        inherited: set[tuple[int, Local]] = set()
        for loan in loans:
            if loan.place.projection[:1] == (Deref(),) or self.iterator(loan.place):
                inherited |= {
                    (held, loan.holder)
                    for held, keeper in state
                    if keeper == loan.place.local and not self.copies(held, loan.holder)
                }
        inherited |= self.captured(state, node)
        ended = {node.defined, *(let_go(node) & self.closing)}
        given = inherited.union((loan.id, loan.holder) for loan in loans)
        state = only(state, lambda pair: pair[1] not in ended)
        live = self.live_after[id(node)]
        return only(state if given <= state else state | given, lambda pair: pair[1] in live)

    def unwind(self, state: Kept, node: Terminator, cleanup: BlockId) -> Kept:
        live = self.live_in[cleanup]
        return only(self.carried(state, node), lambda pair: pair[1] in live)
