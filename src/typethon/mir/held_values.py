from collections.abc import Callable, Iterator
from dataclasses import dataclass

from typethon.mir.body import Body, Call, Node, node_operands, nodes
from typethon.mir.borrowck import BorrowChecker
from typethon.mir.dataflow import states_before
from typethon.mir.lending import places_in
from typethon.mir.reaching_loans import Kept
from typethon.mir.summaries import Summaries
from typethon.mir.variants import ChangedVariants

Leaves = Callable[[Body, Node], bool]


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
        for name in self.leading:
            self.read(summaries.bodies[name])

    def leading_out(self) -> set[str]:
        bodies = self.summaries.bodies
        found = {name for name, body in bodies.items() if any(self.leaves(body, node) for node in nodes(body))}
        size = 0
        while size < len(found):
            size = len(found)
            found |= {name for name, called in self.summaries.calls.items() if called & found}
        return found

    def read(self, body: Body) -> None:
        checker = BorrowChecker(body, self.summaries.fields, self.summaries)
        tested = ChangedVariants(body, self.summaries, checker.shared).all_tested
        always = {checker.shared[t.local] for t in tested if t.local in checker.shared}
        for node, kept in reached(checker):
            called = self.leading.intersection(self.summaries.callees(body, node))
            if called:
                given = set(places_in(node_operands(node)))
                self.crossings[body.name].append(Crossing(called, always | lent(checker, node, kept, given)))
            if self.leaves(body, node):
                self.sites[body.name].append(Leaving(node, always | lent(checker, node, kept, set())))

    def at_sites(self) -> dict[int, set[str]]:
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


def lent(checker: BorrowChecker, node: Node, kept: Kept, given: set[int]) -> set[str]:
    into = node.written if isinstance(node, Call) else None
    used = given if into is None or not into.projection else given | {into.local}
    keepers = used | checker.after[id(node)]
    places = [checker.loans[loan].place.local for loan, keeper in kept if keeper in keepers]
    return {checker.shared[local] for local in [*places, *used] if local in checker.shared}
