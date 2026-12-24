from collections import deque
from collections.abc import Callable
from typing import Protocol, TypeVar

from typethon.mir.body import (
    BasicBlock,
    BlockId,
    Body,
    Drop,
    Local,
    Return,
    Statement,
    Terminator,
    defined,
    successors,
    unwind_of,
)

S = TypeVar("S")


class Analysis(Protocol[S]):
    backward: bool

    def bottom(self) -> S: ...

    def boundary(self) -> S: ...

    def join(self, a: S, b: S) -> S: ...

    def transfer(self, state: S, node: Statement | Terminator) -> S: ...

    def unwind(self, state: S, node: Terminator, cleanup: BlockId) -> S: ...


def join_reached(a: S | None, b: S | None, combine: Callable[[S, S], S]) -> S | None:
    if a is None or b is None:
        return a if b is None else b
    return a if a == b else combine(a, b)


def predecessors(body: Body) -> list[list[BlockId]]:
    preds: list[list[BlockId]] = [[] for _ in body.blocks]
    for b, block in enumerate(body.blocks):
        for s in successors(block.terminator):
            preds[s].append(b)
    return preds


def reverse_postorder(body: Body) -> list[BlockId]:
    seen: set[BlockId] = set()
    order: list[BlockId] = []
    stack: list[tuple[BlockId, list[BlockId]]] = [(0, successors(body.blocks[0].terminator))]
    seen.add(0)
    while stack:
        b, rest = stack[-1]
        if not rest:
            order.append(b)
            stack.pop()
            continue
        nxt = rest.pop(0)
        if nxt not in seen:
            seen.add(nxt)
            stack.append((nxt, successors(body.blocks[nxt].terminator)))
    return order[::-1]


def solve(body: Body, analysis: Analysis[S]) -> list[S]:
    states = [analysis.bottom() for _ in body.blocks]
    preds = predecessors(body)
    order = list(range(len(body.blocks)))
    if analysis.backward:
        order.reverse()
    else:
        states[0] = analysis.boundary()
    work = deque(order)
    queued = set(work)
    while work:
        b = work.popleft()
        queued.discard(b)
        changed = (
            backward_step(body, analysis, states, b, preds)
            if analysis.backward
            else forward_step(body, analysis, states, b)
        )
        for c in changed:
            if c not in queued:
                work.append(c)
                queued.add(c)
    return states


def forward_step(body: Body, analysis: Analysis[S], entry: list[S], b: BlockId) -> list[BlockId]:
    block = body.blocks[b]
    term = block.terminator
    before = at_end(analysis, block, entry[b])
    after = analysis.transfer(before, term)
    unwound = unwind_of(term)
    refine = getattr(analysis, "refine", None)
    changed: list[BlockId] = []
    for s in successors(term):
        if s == unwound:
            state = analysis.unwind(before, term, s)
        else:
            state = after if refine is None else refine(after, term, s)
        joined = analysis.join(entry[s], state)
        if joined != entry[s]:
            entry[s] = joined
            changed.append(s)
    return changed


def backward_step(
    body: Body, analysis: Analysis[S], live_in: list[S], b: BlockId, preds: list[list[BlockId]]
) -> list[BlockId]:
    block = body.blocks[b]
    state = at_end(analysis, block, analysis.transfer(block_end(body, analysis, live_in, b), block.terminator))
    if state == live_in[b]:
        return []
    live_in[b] = state
    return preds[b]


def block_end(body: Body, analysis: Analysis[S], live_in: list[S], b: BlockId) -> S:
    term = body.blocks[b].terminator
    if isinstance(term, Return):
        return analysis.boundary()
    state = analysis.bottom()
    for s in successors(term):
        state = analysis.join(state, live_in[s])
    return state


def at_end(analysis: Analysis[S], block: BasicBlock, state: S) -> S:
    summary = getattr(analysis, "summary", None)
    if summary is not None:
        return summary(state, block)
    for node in reversed(block.statements) if analysis.backward else block.statements:
        state = analysis.transfer(state, node)
    return state


def walk(analysis: Analysis[S], block: BasicBlock, start: S) -> list[S]:
    nodes = (
        [block.terminator, *reversed(block.statements)] if analysis.backward else [*block.statements, block.terminator]
    )
    states = [start]
    for node in nodes:
        states.append(analysis.transfer(states[-1], node))
    return states


def program_order(body: Body, analysis: Analysis[S], results: list[S], b: BlockId) -> list[S]:
    block = body.blocks[b]
    if not analysis.backward:
        return walk(analysis, block, results[b])
    return walk(analysis, block, block_end(body, analysis, results, b))[::-1]


def states_before(body: Body, analysis: Analysis[S], results: list[S], b: BlockId) -> list[S]:
    return program_order(body, analysis, results, b)[:-1]


def states_after(body: Body, analysis: Analysis[S], results: list[S], b: BlockId) -> list[S]:
    return program_order(body, analysis, results, b)[1:]


class Liveness:
    backward = True

    def __init__(self, tracked: set[Local], closing: set[Local] | None = None) -> None:
        self.tracked = tracked
        self.returned = {0} & tracked
        self.closing = closing or set()
        self.known: dict[int, tuple[frozenset[Local], frozenset[Local]]] = {}

    def bottom(self) -> frozenset[Local]:
        return frozenset()

    def boundary(self) -> frozenset[Local]:
        return frozenset()

    def join(self, a: frozenset[Local], b: frozenset[Local]) -> frozenset[Local]:
        return a | b

    def summary(self, state: frozenset[Local], block: BasicBlock) -> frozenset[Local]:
        found = self.known.get(id(block))
        if found is None:
            used: frozenset[Local] = frozenset()
            for node in reversed(block.statements):
                used = self.transfer(used, node)
            assigned = frozenset(local for node in block.statements if (local := defined(node)) is not None)
            found = self.known[id(block)] = (used, assigned)
        used, assigned = found
        after = used | (state - assigned)
        return state if after == state else after

    def transfer(self, state: frozenset[Local], node: Statement | Terminator) -> frozenset[Local]:
        local = defined(node)
        if local in state:
            state = state - {local}
        if isinstance(node, Return):
            return state | self.returned
        if isinstance(node, Drop) and node.place.local in self.closing:
            state = state | {node.place.local}
        return state if state.issuperset(node.uses) else state | self.tracked.intersection(node.uses)

    def unwind(self, state: frozenset[Local], node: Terminator, cleanup: BlockId) -> frozenset[Local]:
        return self.transfer(state, node)
