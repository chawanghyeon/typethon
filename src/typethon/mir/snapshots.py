from collections.abc import Iterator
from dataclasses import replace

from typethon.middle.program import Program
from typethon.middle.types import ClassT, Kind, OpaqueT, Type, immutable
from typethon.mir.body import (
    Assign,
    BasicBlock,
    Body,
    Copy,
    Deref,
    Drop,
    Keep,
    Local,
    LocalDecl,
    Move,
    Node,
    Place,
    Ref,
    RefKind,
    Resume,
    Return,
    Statement,
    Use,
    nodes,
    place_type,
)
from typethon.mir.held_values import HeldValues, Leaves, Passage, reached
from typethon.mir.lending import lent_on
from typethon.mir.loans import Loan
from typethon.mir.summaries import Summaries

GUARDS = (Kind.NAMED, Kind.INDEXED)


class Snapshots:
    def __init__(self, values: HeldValues, name: str) -> None:
        self.values, self.fields = values, values.summaries.fields
        self.checker = values.checker(name)
        self.body = self.checker.body
        borrows = [n for n in nodes(self.body) if isinstance(n, Assign) and isinstance(n.rvalue, Ref)]
        self.taken = {loan: node for node in borrows for loan in self.lent_at(node)}
        self.keeps = {node.holder: node for node in nodes(self.body) if isinstance(node, Keep)}
        self.lasting = self.outliving()
        self.made: dict[int, Local] = {}
        self.restored: dict[Local, Assign] = {}

    def lent_at(self, node: Node) -> set[int]:
        return {loan.id for loan in self.checker.loan_analysis.loans.get(id(node), [])}

    def outliving(self) -> set[int]:
        lent = {0} | lent_on(self.body)
        found = {loan.id for loan in self.checker.loans if loan.holder in lent}
        for node, kept in reached(self.checker):
            again = self.lent_at(node)
            found |= {loan for loan, keeper in kept if keeper in lent or loan in again}
        return found

    def type_at(self, place: Place) -> Type:
        return place_type(self.body, place, self.fields)

    def of_module(self, local: Local) -> bool:
        return self.body.locals[local].kind is Kind.GLOBAL and local in self.checker.shared

    def restorable(self, loan: Loan) -> bool:
        keep, t = self.keeps.get(loan.holder), self.type_at(loan.place)
        if keep is None:
            return self.body.locals[loan.holder].kind not in GUARDS
        whole = all(isinstance(step, Deref) for step in loan.place.projection)
        return whole and keep.place == Place(loan.holder, (Deref(),)) and not has_parts(t)

    def copyable(self, loan: Loan) -> bool:
        borrowed = loan.id in self.taken and loan.id not in self.lasting and loan.kind is RefKind.SHARED
        return borrowed and immutable(self.type_at(loan.place)) and self.restorable(loan)

    def released_at(self, found: Passage, always: set[str]) -> list[Loan]:
        text = self.checker.shared
        loans = [loan for loan in found.loans if self.of_module(loan.place.local)]
        stays = always | {text[local] for local in found.used if self.of_module(local)}
        stays |= {text[loan.place.local] for loan in loans if not self.copyable(loan)}
        return [loan for loan in loans if text[loan.place.local] not in stays]

    def run(self) -> None:
        always = self.values.tested(self.checker)
        for loan in [loan for at in self.values.passages(self.checker) for loan in self.released_at(at, always)]:
            self.hold(loan)
        for block in self.body.blocks if self.made else []:
            block.statements = [new for old in block.statements for new in self.rewritten(old)]
            self.release(block)

    def hold(self, loan: Loan) -> None:
        node = self.taken[loan.id]
        if id(node) in self.made:
            return
        held = self.body.locals[loan.holder]
        self.body.locals.append(LocalDecl(self.type_at(loan.place), Kind.TEMP, held.named_by))
        self.made[id(node)] = len(self.body.locals) - 1
        if loan.holder in self.keeps:
            self.restored[loan.holder] = node

    def rewritten(self, node: Statement) -> Iterator[Statement]:
        if isinstance(node, Assign) and isinstance(node.rvalue, Ref) and id(node) in self.made:
            made = Place(self.made[id(node)])
            yield from self.dropped(made)
            yield Assign(made, Use(Copy(node.rvalue.place)), node.span)
            yield replace(node, rvalue=replace(node.rvalue, place=made))
        elif isinstance(node, Keep) and node.holder in self.restored:
            taken = self.restored[node.holder]
            assert isinstance(taken.rvalue, Ref)
            yield Drop(taken.rvalue.place, node.span)
            yield Assign(taken.rvalue.place, Use(Move(Place(self.made[id(taken)]))), node.span)
        else:
            yield node

    def dropped(self, made: Place) -> list[Statement]:
        return [Drop(made, self.body.span)] if self.body.locals[made.local].owns_heap else []

    def release(self, block: BasicBlock) -> None:
        drops = [drop for local in self.made.values() for drop in self.dropped(Place(local))]
        if isinstance(block.terminator, Return):
            block.statements += drops
        elif isinstance(block.terminator, Resume):
            block.statements = [*drops, *block.statements]


def has_parts(t: Type) -> bool:
    return isinstance(t, ClassT) or (isinstance(t, OpaqueT) and t.rules.open != "")


def copy_read_values(prog: Program, bodies: list[Body], leaves: Leaves) -> None:
    if not any(leaves(body, node) for body in bodies for node in nodes(body)):
        return
    summaries = Summaries(prog, bodies)
    values = HeldValues(summaries, leaves)
    for name in sorted(values.leading) if summaries.changed else []:
        Snapshots(values, name).run()
