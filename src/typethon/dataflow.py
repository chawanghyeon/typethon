from collections import deque
from typing import Protocol, TypeVar

from typethon.mir import BasicBlock, BlockId, Body, Return, Statement, Terminator, successors

S = TypeVar("S")


class Analysis(Protocol[S]):
    backward: bool

    def bottom(self) -> S: ...

    def boundary(self) -> S: ...

    def join(self, a: S, b: S) -> S: ...

    def transfer(self, state: S, node: Statement | Terminator) -> S: ...


def predecessors(body: Body) -> list[list[BlockId]]:
    preds: list[list[BlockId]] = [[] for _ in body.blocks]
    for b, block in enumerate(body.blocks):
        for s in successors(block.terminator):
            preds[s].append(b)
    return preds


def solve(body: Body, analysis: Analysis[S]) -> list[S]:
    if analysis.backward:
        return solve_backward(body, analysis)
    return solve_forward(body, analysis)


def solve_forward(body: Body, analysis: Analysis[S]) -> list[S]:
    entry = [analysis.bottom() for _ in body.blocks]
    entry[0] = analysis.boundary()
    work = deque(range(len(body.blocks)))
    queued = set(work)
    while work:
        b = work.popleft()
        queued.discard(b)
        block = body.blocks[b]
        state = walk(analysis, block, entry[b])[-1]
        for s in successors(block.terminator):
            joined = analysis.join(entry[s], state)
            if joined != entry[s]:
                entry[s] = joined
                if s not in queued:
                    work.append(s)
                    queued.add(s)
    return entry


def block_end(body: Body, analysis: Analysis[S], live_in: list[S], b: BlockId) -> S:
    term = body.blocks[b].terminator
    if isinstance(term, Return):
        return analysis.boundary()
    state = analysis.bottom()
    for s in successors(term):
        state = analysis.join(state, live_in[s])
    return state


def solve_backward(body: Body, analysis: Analysis[S]) -> list[S]:
    live_in = [analysis.bottom() for _ in body.blocks]
    preds = predecessors(body)
    work = deque(reversed(range(len(body.blocks))))
    queued = set(work)
    while work:
        b = work.popleft()
        queued.discard(b)
        state = walk(analysis, body.blocks[b], block_end(body, analysis, live_in, b))[-1]
        if state != live_in[b]:
            live_in[b] = state
            for p in preds[b]:
                if p not in queued:
                    work.append(p)
                    queued.add(p)
    return live_in


def walk(analysis: Analysis[S], block: BasicBlock, start: S) -> list[S]:
    nodes = (
        [block.terminator, *reversed(block.statements)] if analysis.backward else [*block.statements, block.terminator]
    )
    states = [start]
    for node in nodes:
        states.append(analysis.transfer(states[-1], node))
    return states


def states_before(body: Body, analysis: Analysis[S], results: list[S], b: BlockId) -> list[S]:
    block = body.blocks[b]
    if not analysis.backward:
        return walk(analysis, block, results[b])[:-1]
    return walk(analysis, block, block_end(body, analysis, results, b))[:0:-1]
