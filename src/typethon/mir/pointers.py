from collections.abc import Iterable
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace

from typethon.middle.function_names import FIELD_LOCAL, KEY_LOCAL, SWAP_LOCAL
from typethon.middle.types import NONE, Fields, Kind, OptT, holds_loans, immutable
from typethon.mir.body import (
    Aggregate,
    Assign,
    Await,
    BasicBlock,
    BlockId,
    Body,
    Call,
    Deref,
    Drop,
    Field,
    Goto,
    Local,
    LocalDecl,
    Move,
    Place,
    Ref,
    RefKind,
    Resume,
    Return,
    Rvalue,
    Statement,
    Terminator,
    Use,
    borrow_of,
    lent_to_change,
    movable,
    moves_part,
    moves_whole,
    node_operands,
    node_places,
    place_type,
    rvalue_operands,
    span_of_node,
)
from typethon.mir.dataflow import join_reached, solve, states_before
from typethon.mir.lending import passes_on
from typethon.mir.rewrite import Node, exchanged, reads_through, renamed, through

OWNERS = (Kind.LOCAL, Kind.TEMP, Kind.OWN)
HELD = Field("val")
ELSEWHERE = -1


def handed(node: Statement | Terminator) -> Place | None:
    if not isinstance(node, Assign) or node.place.projection or not passes_on(node.rvalue):
        return None
    op = next(iter(rvalue_operands(node.rvalue)), None)
    return op.place if isinstance(op, Move) else None


def is_empty(value: Rvalue) -> bool:
    return isinstance(value, Aggregate) and isinstance(value.ty, OptT) and not value.operands


def pointable(decl: LocalDecl) -> bool:
    owner = decl.ref is None and decl.ty != NONE and not immutable(decl.ty) and not holds_loans(decl.ty)
    return owner and not (decl.name or "").startswith((FIELD_LOCAL, KEY_LOCAL, SWAP_LOCAL))


@dataclass
class Handing:
    body: Body
    fields: Fields

    def __post_init__(self) -> None:
        nodes = [node for block in self.body.blocks for node in block.statements]
        found = [(node.place.local, handed(node)) for node in nodes if isinstance(node, Assign)]
        self.given = [(to, place) for to, place in found if place is not None]
        empty = [node.place for node in nodes if isinstance(node, Assign) and is_empty(node.rvalue)]
        self.empty = {place.local for place in empty if not place.projection}

    def onward(self, local: Local) -> set[Local]:
        if self.body.locals[local].kind is Kind.LOCAL:
            return {local}
        targets = {to for to, place in self.given if place == Place(local)}
        return {named for to in targets for named in self.onward(to)}

    def named(self, reached: Iterable[Local]) -> set[Local]:
        found = {local for start in reached for local in self.onward(start)}
        return {local for local in found if pointable(self.body.locals[local])}

    def takers(self, source: Local) -> set[Local]:
        given = [to for to, p in self.given if p.local == source and moves_whole(self.body, p)]
        return self.named(to for to in given if to not in self.body.asides)

    def exchanged(self, named: AbstractSet[Local]) -> set[Local]:
        steps = [{to, place.local} for to, place in self.given]
        swapped, found = [step for step in steps if step & self.body.asides], {*named}
        while grown := {local for step in swapped if step & found for local in step} - found:
            found |= grown
        return found

    def stored(self, place: Place) -> bool:
        return not movable(self.body, place) and not moves_part(self.body, place, self.fields)

    def from_places(self) -> set[Local]:
        return self.named(to for to, place in self.given if self.stored(place))

    def lending_temps(self, named: Local) -> set[Local]:
        passed = {p.local for to, p in self.given if to == named and self.temporary(p)}
        size = 0
        while size < len(passed):
            size = len(passed)
            passed |= {p.local for to, p in self.given if to in passed and self.temporary(p)}
        lent = {local for local in passed if self.lends_from(local)}
        while grown := {to for to, p in self.given if p.local in lent and to in passed} - lent:
            lent |= grown
        return lent

    def temporary(self, place: Place) -> bool:
        return not place.projection and self.body.locals[place.local].kind is Kind.TEMP

    def lends_from(self, local: Local) -> bool:
        return local in self.empty or any(to == local and not self.temporary(place) for to, place in self.given)


def rebind_params(body: Body) -> None:
    targets = {node.written for block in body.blocks for node in [*block.statements, block.terminator]}
    owned = [local for local in range(1, body.arg_count + 1) if body.locals[local].kind is Kind.OWN]
    given = [local for local in owned if Place(local) in targets and pointable(body.locals[local])]
    if not given:
        return
    names = {local: len(body.locals) + k for k, local in enumerate(given)}
    body.locals += [replace(body.locals[local], kind=Kind.LOCAL) for local in given]
    for block in body.blocks:
        ends = isinstance(block.terminator, Return | Resume)
        kept = [s for s in block.statements if ends and isinstance(s, Drop) and s.place.local in names]
        block.statements = [*(renamed(s, names) for s in block.statements), *kept]
        block.terminator = renamed(block.terminator, names)
    body.blocks[0].statements[:0] = [Assign(Place(names[p]), Use(Move(Place(p))), body.span) for p in given]


def change_globals(body: Body) -> None:
    refs = [borrow_of(node) for block in body.blocks for node in block.statements]
    lent = {ref.place.local for ref in refs if isinstance(ref, Ref) and ref.kind is RefKind.MUT}
    for local in lent:
        if body.locals[local].kind is Kind.GLOBAL:
            body.locals[local] = replace(body.locals[local], ref=RefKind.MUT)


class Pointing:
    def __init__(self, body: Body, fields: Fields, named: AbstractSet[Local]) -> None:
        handing = Handing(body, fields)
        self.body, self.fields = body, fields
        self.stands = {temp: local for local in sorted(named) for temp in handing.lending_temps(local)}
        self.stands |= {local: local for local in named}
        self.made: dict[Local, list[Local]] = {local: [] for local in named}
        self.kinds = dict.fromkeys(named, RefKind.SHARED)
        self.owned = [BasicBlock(b.statements, b.terminator) for b in body.blocks]
        for local in named & self.changed():
            self.kinds[local] = RefKind.MUT
        for local, kind in self.kinds.items():
            decl = body.locals[local]
            body.locals[local] = replace(decl, kind=Kind.BORROW, ref=kind, nullable=isinstance(decl.ty, OptT))
        self.current = body.blocks[0]

    def changed(self) -> set[Local]:
        nodes = [node for block in self.owned for node in [*block.statements, block.terminator]]
        targets = [p for node in nodes if (p := node.written) is not None and p.projection]
        changed = {p.local for p in targets} | lent_to_change(self.owned)
        given = [(self.stands.get(to), place.local) for to, place in Handing(self.body, self.fields).given]
        while grown := {source for to, source in given if to in changed} - changed:
            changed |= grown
        return changed

    def run(self) -> None:
        for block, owned in zip(list(self.body.blocks), self.owned, strict=True):
            self.current = block
            block.statements = []
            for k, node in enumerate(owned.statements):
                self.statement(node, owned.statements[k + 1 : k + 2])
            self.terminator(owned.terminator)
        for block in self.body.blocks:
            block.statements = [s for node in block.statements for s in self.released(node)]

    def statement(self, node: Statement, after: list[Statement]) -> None:
        local = None if (target := node_places(node)[1]) is None else self.stands.get(target.local)
        if local is None or (target is not None and target.projection):
            self.push(reads_through(node, self.kinds.keys()))
        elif isinstance(node, Drop):
            if node.place.local == local and not any(s.written == node.place for s in after):
                self.push(node)
        elif isinstance(node, Assign):
            self.assign(local, node)
        else:
            self.push(node)

    def assign(self, local: Local, node: Assign) -> None:
        source = handed(node)
        if source is not None and self.stands.get(source.local) == local and source.local != local:
            return
        if source is not None and not self.is_made(source):
            self.point(local, through(source, self.kinds.keys()), node)
        elif is_empty(node.rvalue):
            self.push(replace(node, place=Place(local)))
        else:
            inner = None if source is None or isinstance(node.rvalue, Use) else Use(Move(source))
            self.hold(local, inner or through(node.rvalue, self.kinds.keys()), node)

    def is_made(self, source: Place) -> bool:
        return not source.projection and self.body.locals[source.local].kind is Kind.TEMP

    def hold(self, local: Local, value: Rvalue, node: Assign) -> None:
        decl = self.body.locals[local]
        moved = value.operand if isinstance(value, Use) else None
        ty = place_type(self.body, moved.place, self.fields) if isinstance(moved, Move) else decl.ty
        self.body.locals.append(LocalDecl(ty, Kind.TEMP, decl.named_by))
        hidden = Place(len(self.body.locals) - 1)
        self.made[local].append(hidden.local)
        self.push(Drop(hidden, node.span))
        self.push(Assign(hidden, value, node.span))
        self.point(local, hidden, node)

    def point(self, local: Local, place: Place, node: Assign) -> None:
        self.push(Assign(Place(local), Ref(place, self.kinds[local]), node.span))

    def terminator(self, node: Terminator) -> None:
        target = node.written
        if target is None or target.projection or target.local not in self.stands:
            self.current.terminator = reads_through(node, self.kinds.keys())
            return
        assert isinstance(node, Call | Await)
        local, decl = self.stands[target.local], self.body.locals[target.local]
        self.body.locals.append(replace(decl, kind=Kind.TEMP, name=None, ref=None, nullable=False))
        result = Place(len(self.body.locals) - 1)
        onward = BasicBlock()
        self.body.blocks.append(onward)
        ended = replace(node, destination=result, target=len(self.body.blocks) - 1)
        ended = reads_through(ended, self.kinds.keys())
        self.current.terminator, self.current = ended, onward
        self.hold(local, Use(Move(result)), Assign(Place(local), Use(Move(result)), node.span))
        self.current.terminator = Goto(node.target)

    def push(self, node: Statement) -> None:
        self.current.statements.append(node)

    def released(self, node: Statement) -> list[Statement]:
        if isinstance(node, Drop) and node.place.local in self.made and not node.place.projection:
            return [Drop(Place(hidden), node.span) for hidden in self.made[node.place.local]]
        return [node]


Pairs = frozenset[tuple[Local, Local]]
Exact = Pairs | None


class Pointed:
    backward = False

    def __init__(self, body: Body, some: bool = False) -> None:
        self.body = body
        self.some = some

    def bottom(self) -> Exact:
        return None

    def boundary(self) -> Exact:
        return frozenset()

    def join(self, a: Exact, b: Exact) -> Exact:
        return join_reached(a, b, Pairs.union if self.some else Pairs.intersection)

    def transfer(self, state: Exact, node: Statement | Terminator) -> Exact:
        local = node.defined
        if local is None or self.body.locals[local].ref is None:
            return state
        kept = frozenset(pair for pair in state or () if pair[0] != local)
        return kept | {(local, owner) for owner in self.owners(state or frozenset(), node)}

    def owners(self, state: Pairs, node: Statement | Terminator) -> set[Local]:
        borrowed = borrow_of(node)
        elsewhere = {ELSEWHERE} if self.some else set()
        if not isinstance(borrowed, Ref):
            return elsewhere
        place = borrowed.place
        if place.projection == (Deref(),):
            return {owner for local, owner in state if local == place.local}
        decl = self.body.locals[place.local]
        owned = not place.projection and decl.ref is None and decl.kind in OWNERS
        return {place.local} if owned else elsewhere

    def unwind(self, state: Exact, node: Terminator, cleanup: BlockId) -> Exact:
        return state


def hidden_owners(body: Body) -> dict[Local, set[Local]]:
    kept = {block.terminator.defined for block in body.blocks}
    made: dict[Local, set[Local]] = {}
    for block in body.blocks:
        for before, node in zip([None, *block.statements], block.statements, strict=False):
            if not isinstance(node, Assign):
                continue
            if not isinstance(before, Drop) or before.place != node.place:
                kept.add(node.place.local)
            if isinstance(node.rvalue, Ref) and not node.rvalue.place.projection:
                made.setdefault(node.place.local, set()).add(node.rvalue.place.local)
    temps = {local for local, decl in enumerate(body.locals) if decl.kind is Kind.TEMP and decl.ref is None}
    return {local: owners & temps - kept for local, owners in made.items()}


class Handover:
    def __init__(self, body: Body) -> None:
        self.body = body
        self.before: list[Statement] = []

    def nodes(self) -> list[Statement | Terminator]:
        return [node for block in self.body.blocks for node in [*block.statements, block.terminator]]

    def unite(self, hidden: dict[Local, set[Local]]) -> None:
        analysis = Pointed(self.body, some=True)
        entry = solve(self.body, analysis)
        same: dict[Local, Local] = {}
        for b, block in enumerate(self.body.blocks):
            states = states_before(self.body, analysis, entry, b)
            for node, state in zip([*block.statements, block.terminator], states, strict=True):
                for op in self.moved(node):
                    owners = {owner for local, owner in state or () if local == op.place.local}
                    if owners <= hidden.get(op.place.local, set()) and self.one_kind(owners):
                        ends = {same.get(owner, owner) for owner in owners}
                        joined = ends | {owner for owner, end in same.items() if end in ends}
                        same |= dict.fromkeys(joined, min(ends))
        for block in self.body.blocks if same else []:
            block.statements = [renamed(node, same) for node in block.statements]
            block.terminator = renamed(block.terminator, same)

    def one_kind(self, owners: set[Local]) -> bool:
        types = {self.body.locals[owner].ty for owner in owners}
        return len(owners) > 1 and len(types) == 1 and not any(map(immutable, types))

    def run(self) -> None:
        if not any(map(self.moved, self.nodes())):
            return
        hidden = hidden_owners(self.body)
        if any(len(owners) > 1 for owners in hidden.values()):
            self.unite(hidden)
        analysis = Pointed(self.body)
        entry = solve(self.body, analysis)
        for b, block in enumerate(self.body.blocks):
            *states, last = states_before(self.body, analysis, entry, b)
            made: list[Statement] = []
            for node, state in zip(block.statements, states, strict=True):
                settled = self.settled(node, dict(state or ()))
                made += [*self.taken(), settled]
            block.terminator = self.settled(block.terminator, dict(last or ()))
            block.statements = [*made, *self.taken()]

    def moved(self, node: Statement | Terminator) -> list[Move]:
        moves = [op for op in node_operands(node) if isinstance(op, Move) and op.place.projection[:1] == (Deref(),)]
        return [op for op in moves if self.body.locals[op.place.local].kind is Kind.BORROW]

    def taken(self) -> list[Statement]:
        before, self.before = self.before, []
        return before

    def settled(self, node: Node, owners: dict[Local, Local]) -> Node:
        for op in self.moved(node) if owners else []:
            owner = owners.get(op.place.local)
            if owner is not None:
                node = self.handed_over(node, op, owner)
        return node

    def handed_over(self, node: Node, op: Move, owner: Local) -> Node:
        decl, rest = self.body.locals[op.place.local], op.place.projection[1:]
        if decl.nullable and not isinstance(self.body.locals[owner].ty, OptT):
            if not rest and (not isinstance(node, Assign) or node.rvalue != Use(op)):
                return node
            if not rest:
                node = replace(node, rvalue=Aggregate(decl.ty, (op,)))
            rest = rest[1:]
        if set(rest) <= {HELD}:
            self.body.locals.append(replace(decl, kind=Kind.TEMP, name=None))
            kept = Assign(
                Place(len(self.body.locals) - 1),
                Use(Move(Place(op.place.local), op.span, op.written)),
                span_of_node(node),
            )
            self.before.append(kept)
        return exchanged(node, op, Move(Place(owner, rest), op.span, op.written))
