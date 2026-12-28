from collections.abc import Callable, Iterator
from dataclasses import dataclass

from typethon.mir.body import Body, Call, Copy, Local, Move, Node, node_operands, nodes
from typethon.mir.borrowck import BorrowChecker
from typethon.mir.dataflow import states_before
from typethon.mir.loans import Loan, carries
from typethon.mir.reaching_loans import Kept
from typethon.mir.summaries import Summaries
from typethon.mir.variants import ChangedVariants

Leaves = Callable[[Body, Node], bool]


@dataclass(frozen=True)
class Passage:
    node: Node
    called: set[str]
    loans: list[Loan]
    used: set[Local]

    def held(self, shared: dict[Local, str]) -> set[str]:
        return {shared[local] for local in [*(loan.place.local for loan in self.loans), *self.used] if local in shared}


@dataclass(frozen=True)
class Leaving:
    node: Node
    held: set[str]


@dataclass(frozen=True)
class Crossing:
    called: set[str]
    held: set[str]


class HeldValues:
    def __init__(self, summaries: Summaries, leaves: Leaves) -> None:
        self.summaries = summaries
        self.leaves = leaves
        self.leading = self.leading_out()
        self.sites: dict[str, list[Leaving]] = {name: [] for name in self.leading}
        self.crossings: dict[str, list[Crossing]] = {name: [] for name in self.leading}

    def leading_out(self) -> set[str]:
        bodies = self.summaries.bodies
        found = {name for name, body in bodies.items() if any(self.leaves(body, node) for node in nodes(body))}
        size = 0
        while size < len(found):
            size = len(found)
            found |= {name for name, called in self.summaries.calls.items() if called & found}
        return found

    def checker(self, name: str) -> BorrowChecker:
        return BorrowChecker(self.summaries.bodies[name], self.summaries.fields, self.summaries)

    def tested(self, checker: BorrowChecker) -> set[str]:
        tested = ChangedVariants(checker.body, self.summaries, checker.shared).all_tested
        return {checker.shared[t.local] for t in tested if t.local in checker.shared}

    def passages(self, checker: BorrowChecker) -> Iterator[Passage]:
        for node, kept in reached(checker):
            called = self.leading.intersection(self.summaries.callees(checker.body, node))
            if called:
                yield passage(checker, node, kept, called)
            if self.leaves(checker.body, node):
                yield passage(checker, node, kept, set())

    def read(self, name: str) -> None:
        checker = self.checker(name)
        always = self.tested(checker)
        for found in self.passages(checker):
            held = always | found.held(checker.shared)
            if found.called:
                self.crossings[name].append(Crossing(found.called, held))
            else:
                self.sites[name].append(Leaving(found.node, held))

    def at_sites(self) -> dict[int, set[str]]:
        for name in self.leading:
            self.read(name)
        whole: dict[str, set[str]] = {name: set() for name in self.leading}
        pending = list(self.leading)
        while pending:
            name = pending.pop()
            for crossing in self.crossings[name]:
                held = whole[name] | crossing.held
                grown = [callee for callee in crossing.called if not held <= whole[callee]]
                whole.update({callee: whole[callee] | held for callee in grown})
                pending += grown
        return {id(site.node): site.held | whole[name] for name, sites in self.sites.items() for site in sites}


def reached(checker: BorrowChecker) -> Iterator[tuple[Node, Kept]]:
    for b, block in enumerate(checker.body.blocks):
        states = states_before(checker.body, checker.loan_analysis, checker.reach, b)
        yield from zip([*block.statements, block.terminator], states, strict=True)


def passage(checker: BorrowChecker, node: Node, kept: Kept, called: set[str]) -> Passage:
    given = passed(checker.body, node) if called else set[Local]()
    into = node.written if isinstance(node, Call) else None
    used = given if into is None or not into.projection else given | {into.local}
    keepers = used | checker.after[id(node)]
    return Passage(node, called, [checker.loans[loan] for loan, keeper in kept if keeper in keepers], used)


def passed(body: Body, node: Node) -> set[Local]:
    places = [op.place for op in node_operands(node) if isinstance(op, Copy | Move)]
    lent = [place for place in places if carries(body.locals[place.local])]
    return {place.local for place in lent if not place.projection or body.locals[place.local].shallow}
