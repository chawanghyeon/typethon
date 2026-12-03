from collections import deque
from typing import Protocol, TypeVar

from typethon.mir import BlockId, Body, Return, Statement, Terminator, successors

S = TypeVar("S")


class Analysis(Protocol[S]):
    backward: bool

    def bottom(self) -> S: ...

    def boundary(self) -> S: ...

    def join(self, a: S, b: S) -> S: ...

    def statement(self, state: S, stmt: Statement) -> S: ...

    def terminator(self, state: S, term: Terminator) -> S: ...


def predecessors(body: Body) -> list[list[BlockId]]:
    preds: list[list[BlockId]] = [[] for _ in body.blocks]
    for b, block in enumerate(body.blocks):
        for s in successors(block.terminator):
            preds[s].append(b)
    return preds


def solve(body: Body, analysis: Analysis[S]) -> list[S]:
    if analysis.backward:
        return _solve_backward(body, analysis)
    return _solve_forward(body, analysis)


def _solve_forward(body: Body, analysis: Analysis[S]) -> list[S]:
    entry = [analysis.bottom() for _ in body.blocks]
    entry[0] = analysis.boundary()
    work = deque(range(len(body.blocks)))
    queued = set(work)
    while work:
        b = work.popleft()
        queued.discard(b)
        state = entry[b]
        block = body.blocks[b]
        for stmt in block.statements:
            state = analysis.statement(state, stmt)
        state = analysis.terminator(state, block.terminator)
        for s in successors(block.terminator):
            joined = analysis.join(entry[s], state)
            if joined != entry[s]:
                entry[s] = joined
                if s not in queued:
                    work.append(s)
                    queued.add(s)
    return entry


def _block_end(body: Body, analysis: Analysis[S], live_in: list[S], b: BlockId) -> S:
    term = body.blocks[b].terminator
    if isinstance(term, Return):
        return analysis.boundary()
    state = analysis.bottom()
    for s in successors(term):
        state = analysis.join(state, live_in[s])
    return state


def _solve_backward(body: Body, analysis: Analysis[S]) -> list[S]:
    live_in = [analysis.bottom() for _ in body.blocks]
    preds = predecessors(body)
    work = deque(reversed(range(len(body.blocks))))
    queued = set(work)
    while work:
        b = work.popleft()
        queued.discard(b)
        block = body.blocks[b]
        state = analysis.terminator(_block_end(body, analysis, live_in, b), block.terminator)
        for stmt in reversed(block.statements):
            state = analysis.statement(state, stmt)
        if state != live_in[b]:
            live_in[b] = state
            for p in preds[b]:
                if p not in queued:
                    work.append(p)
                    queued.add(p)
    return live_in


def states_before(body: Body, analysis: Analysis[S], results: list[S], b: BlockId) -> list[S]:
    block = body.blocks[b]
    if not analysis.backward:
        state = results[b]
        states = [state]
        for stmt in block.statements:
            state = analysis.statement(state, stmt)
            states.append(state)
        return states
    state = analysis.terminator(_block_end(body, analysis, results, b), block.terminator)
    states = [state]
    for stmt in reversed(block.statements):
        state = analysis.statement(state, stmt)
        states.append(state)
    return states[::-1]
