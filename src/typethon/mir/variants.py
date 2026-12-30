from collections.abc import Callable, Collection
from dataclasses import dataclass, field, replace
from functools import partial
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Note, Span, error_in, help_only
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import FnDef
from typethon.middle.types import (
    CHANGED_KIND,
    JSON_VALUE,
    NONE,
    Kind,
    OptT,
    Type,
    UnionT,
    members_of,
    required_type,
)
from typethon.mir.body import (
    Assert,
    Assign,
    Await,
    BasicBlock,
    BinaryOp,
    BlockId,
    Body,
    Call,
    ClassTest,
    Constant,
    Copy,
    Deref,
    Downcast,
    Drop,
    Field,
    Local,
    Move,
    Node,
    Operand,
    Place,
    Projection,
    Ref,
    RefKind,
    Rvalue,
    SwitchInt,
    Terminator,
    UnaryOp,
    Use,
    Yield,
    node_operands,
    node_places,
    nodes,
    place_type,
    project_type,
    replaced,
    span_of_node,
    successors,
)
from typethon.mir.chains import chain_to_store
from typethon.mir.dataflow import join_reached, reverse_postorder, solve, states_before
from typethon.mir.loans import carries, lenders, place_text
from typethon.mir.summaries import Effect, Running, Summaries

Steps = tuple[Projection, ...]
HAS, TAG, VAL = Field("has"), Field("tag"), Field("val")
TESTS = (Intrinsic.NONEMPTY, FnDef(f"{JSON_VALUE}.$is_kind"))


@dataclass(frozen=True)
class Tested:
    local: Local
    steps: Steps
    ty: Type = field(compare=False)
    place: Place = field(compare=False)
    absent: bool = False

    @property
    def optional(self) -> bool:
        return isinstance(self.ty, OptT)

    def settled(self, step: Projection, others: frozenset[Projection]) -> bool:
        return isinstance(self.ty, UnionT) and len(others | {step}) == len(self.ty.members)

    def ruled_out(self, member: Projection, others: frozenset[Projection]) -> bool:
        return len(others) == len(members_of(required_type(self.ty))) if self.absent else member in others


@dataclass(frozen=True)
class Doubt:
    tested: Tested
    span: Span
    others: frozenset[Projection] = frozenset()


Doubts = frozenset[Doubt]
Answer = tuple[Doubts, Doubts]


@dataclass(frozen=True)
class Known:
    doubts: Doubts = frozenset()
    answers: dict[Local, Answer] = field(default_factory=dict)

    def answer(self, local: Local) -> Answer:
        return self.answers.get(local, (self.doubts, self.doubts))

    def with_answers(self, answers: dict[Local, Answer]) -> "Known":
        same = (self.doubts, self.doubts)
        return Known(self.doubts, {local: answer for local, answer in answers.items() if answer != same})

    def each(self, change: Callable[[Doubts], Doubts]) -> "Known":
        answers = {local: (change(when), change(otherwise)) for local, (when, otherwise) in self.answers.items()}
        return Known(change(self.doubts)).with_answers(answers)

    def joined(self, other: "Known") -> "Known":
        answers = {}
        for local in self.answers.keys() | other.answers.keys():
            (when, otherwise), (also, or_else) = self.answer(local), other.answer(local)
            answers[local] = (when | also, otherwise | or_else)
        return Known(self.doubts | other.doubts).with_answers(answers)


def bare(place: Place) -> Steps:
    return tuple(step for step in place.projection if not isinstance(step, Deref | Downcast))


def chosen(ty: Type, step: Projection) -> bool:
    if isinstance(step, Field):
        return (isinstance(ty, OptT) and step != HAS) or (isinstance(ty, UnionT) and step != TAG)
    return isinstance(step, Downcast)


def holds(outer: Place, inner: Tested) -> bool:
    steps = bare(outer)
    return outer.local == inner.local and inner.steps[: len(steps)] == steps


def moved_to(tested: Tested, old: Place, new: Place) -> Tested:
    beneath, above = list(tested.place.projection), len(bare(old))
    while above:
        above -= bare(Place(tested.local, (beneath.pop(0),))) != ()
    place = Place(new.local, (*new.projection, *beneath))
    return replace(tested, local=place.local, steps=bare(place), place=place)


def outside(doubts: Doubts, place: Place) -> Doubts:
    return frozenset(doubt for doubt in doubts if not holds(place, doubt.tested))


def doubted(doubts: Doubts, changed: dict[Tested, Span]) -> Doubts:
    kept = frozenset(doubt for doubt in doubts if doubt.tested not in changed)
    return kept | {Doubt(tested, span) for tested, span in changed.items()}


def touched(node: Node) -> tuple[Place, ...]:
    reads, target = node_places(node)
    return reads if target is None else (*reads, target)


def swaps(node: Node) -> TypeGuard[Call]:
    return isinstance(node, Call) and node.callee is Intrinsic.SWAP


def lent_to_change(node: Node) -> set[Local]:
    lent = node.rvalue if isinstance(node, Assign) else None
    return {lent.place.local} if isinstance(lent, Ref) and lent.kind is RefKind.MUT else set()


class Tests:
    def __init__(self, body: Body, summaries: Summaries) -> None:
        self.body = body
        self.fields = summaries.fields

    def chosen_in(self, place: Place) -> list[tuple[Tested, Projection]]:
        found: list[tuple[Tested, Projection]] = []
        ty = self.body.locals[place.local].ty
        for k, step in enumerate(place.projection):
            before = Place(place.local, place.projection[:k])
            if chosen(ty, step):
                found.append((Tested(place.local, bare(before), ty, before), step))
            ty = project_type(ty, step, self.fields)
        return found

    def believed(self, block: BasicBlock) -> tuple[Tested, Projection] | None:
        term, last = block.terminator, block.statements[-1] if block.statements else None
        if not isinstance(term, Assert) or term.message != CHANGED_KIND or not isinstance(last, Assign):
            return None
        rv = last.rvalue
        asked = rv.operand if isinstance(rv, UnaryOp) else rv.left if isinstance(rv, BinaryOp) else None
        if not isinstance(asked, Copy | Move):
            return None
        place, absent = asked.place.outer, isinstance(rv, UnaryOp)
        member = Field(f"m{rv.right.value}") if isinstance(rv, BinaryOp) and isinstance(rv.right, Constant) else VAL
        return Tested(place.local, bare(place), place_type(self.body, place, self.fields), place, absent), member

    def without(self, doubts: Doubts, place: Place, kind: type[OptT] | type[UnionT], absent: bool = False) -> Doubts:
        steps = bare(place)
        mine = [d for d in doubts if (d.tested.local, d.tested.steps) == (place.local, steps)]
        return doubts - {d for d in mine if isinstance(d.tested.ty, kind) and d.tested.absent is absent}

    def other_than(self, doubts: Doubts, place: Place, member: Projection) -> Doubts:
        mine = doubts - self.without(doubts, place, UnionT)
        if place.projection[-1:] == (VAL,):
            mine |= doubts - self.without(doubts, place.outer, OptT, absent=True)
        return (doubts - mine) | {replace(doubt, others=doubt.others | {member}) for doubt in mine}

    def if_optional(self, known: Known, place: Place) -> Answer | None:
        return self.presence(known, place) if isinstance(place_type(self.body, place, self.fields), OptT) else None

    def presence(self, known: Known, place: Place) -> Answer:
        inner = Place(place.local, (*bare(place), VAL))
        when, otherwise = (known.doubts, known.doubts) if bare(place) else known.answer(place.local)
        return self.without(when, place, OptT), self.without(outside(otherwise, inner), place, OptT, absent=True)

    def asks(self, place: Place, step: Field, kind: type[OptT] | type[UnionT]) -> Place | None:
        base = place.outer
        found = place.projection[-1:] == (step,) and isinstance(place_type(self.body, base, self.fields), kind)
        return base if found else None

    def of_operand(self, known: Known, op: Operand) -> Answer | None:
        if not isinstance(op, Copy | Move):
            return None
        present = self.asks(op.place, HAS, OptT)
        if present is not None:
            return self.presence(known, present)
        if not op.place.projection and op.place.local in known.answers:
            return known.answers[op.place.local]
        return self.if_optional(known, op.place)

    def of_rvalue(self, known: Known, rv: Rvalue) -> Answer | None:
        if isinstance(rv, Use):
            return self.of_operand(known, rv.operand)
        if isinstance(rv, Ref):
            return self.if_optional(known, rv.place) or self.if_class(known, rv.place)
        if isinstance(rv, ClassTest):
            return self.if_class(known, rv.place)
        if isinstance(rv, UnaryOp) and rv.op == "Not":
            answer = self.of_operand(known, rv.operand)
            return None if answer is None else (answer[1], answer[0])
        return self.of_comparison(known, rv) if isinstance(rv, BinaryOp) else None

    def if_class(self, known: Known, place: Place) -> Answer:
        return known.doubts - self.classes_of(known.doubts, place), known.doubts

    def classes_of(self, doubts: Doubts, place: Place) -> Doubts:
        mine = [d for d in doubts if (d.tested.local, d.tested.steps) == (place.local, bare(place))]
        return frozenset(d for d in mine if not isinstance(d.tested.ty, OptT | UnionT))

    def of_comparison(self, known: Known, rv: BinaryOp) -> Answer | None:
        if rv.op not in ("Eq", "NotEq"):
            return None
        union = self.asks(rv.left.place, TAG, UnionT) if isinstance(rv.left, Copy | Move) else None
        if union is not None and isinstance(rv.right, Constant):
            answer = (
                self.without(known.doubts, union, UnionT),
                self.other_than(known.doubts, union, Field(f"m{rv.right.value}")),
            )
        else:
            answer = self.of_equal(known, rv.left, rv.right) or self.of_equal(known, rv.right, rv.left)
        return answer if answer is None or rv.op == "Eq" else (answer[1], answer[0])

    def of_equal(self, known: Known, op: Operand, other: Operand) -> Answer | None:
        types = [
            place_type(self.body, o.place, self.fields) if isinstance(o, Copy | Move) else o.ty for o in (op, other)
        ]
        if not isinstance(types[0], OptT) or isinstance(types[1], OptT) or types[1] == NONE:
            return None
        answer = self.of_operand(known, op)
        return None if answer is None else (answer[0], known.doubts)


class ChangedVariants:
    backward = False

    def __init__(self, body: Body, summaries: Summaries, shared: dict[Local, str]) -> None:
        self.body = body
        self.summaries = summaries
        self.shared = shared
        self.lent = lenders(body.locals, body.blocks, changing=True)
        self.tests = Tests(body, summaries)
        places = [place for node in nodes(body) for place in touched(node)]
        asserted = [(block.terminator, self.tests.believed(block)) for block in body.blocks]
        self.believed = {id(term): belief for term, belief in asserted if belief is not None}
        self.all_tested = {tested: None for place in places for tested, _ in self.tests.chosen_in(place)}
        self.all_tested |= {tested: None for tested, _ in self.believed.values()}
        blocks = [(block.statements, replaced(body.locals, block.statements)) for block in body.blocks]
        self.ended = {id(steps[k]): steps[k - 1] for steps, stored in blocks for k in stored}
        self.disturbed: dict[int, dict[Tested, Span]] = {}

    def aliases(self, place: Place, seen: frozenset[Local] = frozenset()) -> list[Place]:
        if place.local in seen:
            return []
        known = seen | {place.local}
        sources = [Place(p.local, (*p.projection, *place.projection)) for p in self.lent.get(place.local, [])]
        return [place, *(found for source in sources for found in self.aliases(source, known))]

    def bottom(self) -> Known | None:
        return None

    def boundary(self) -> Known | None:
        return Known()

    def join(self, a: Known | None, b: Known | None) -> Known | None:
        return join_reached(a, b, Known.joined)

    def transfer(self, state: Known | None, node: Node) -> Known | None:
        after, ended = self.stored(state, node), self.ended.get(id(node))
        return after if ended is None else self.unwind(after, ended)

    def exchanged(self, node: Call, doubts: Doubts) -> Doubts:
        sides = [self.aliases(op.place) for op in node.args if isinstance(op, Copy | Move)]
        found: set[Doubt] = set()
        for doubt in doubts:
            kept = doubt.tested
            within = [(p, k) for k, side in enumerate(sides) for p in side if holds(p, kept)]
            found |= {replace(doubt, tested=moved_to(kept, p, other)) for p, k in within for other in sides[1 - k]}
            found |= set() if within else {doubt}
        return frozenset(found)

    def stored(self, state: Known | None, node: Node) -> Known | None:
        left, target = self.unwind(state, node), node.written
        if left is not None and swaps(node):
            return left.each(partial(self.exchanged, node))
        if left is None or target is None:
            return left
        after = left.each(partial(outside, place=target))
        stale = {target.local, *lent_to_change(node)}
        answers = {local: answer for local, answer in after.answers.items() if local not in stale}
        answer = None if target.projection else self.answered(left, node)
        return after.with_answers(answers if answer is None else {**answers, target.local: answer})

    def answered(self, known: Known, node: Node) -> Answer | None:
        if isinstance(node, Assign):
            return self.tests.of_rvalue(known, node.rvalue)
        if isinstance(node, Call) and node.callee in TESTS:
            answer = self.tests.of_operand(known, node.args[0])
            return None if answer is None else (answer[0], known.doubts)
        return None

    def refine(self, state: Known | None, term: Terminator, succ: BlockId) -> Known | None:
        if state is None or not isinstance(term, SwitchInt | Assert) or len(set(successors(term))) == 1:
            return state
        tested = term.discr if isinstance(term, SwitchInt) else term.cond
        held = succ == (term.then if isinstance(term, SwitchInt) else term.target)
        answer = self.tests.of_operand(state, tested) or (state.doubts, state.doubts)
        after = Known(answer[0] if held else answer[1])
        if not isinstance(tested, Copy | Move) or tested.place.projection:
            return after.with_answers(state.answers)
        known: Answer = (after.doubts, frozenset()) if held else (frozenset(), after.doubts)
        return after.with_answers({**state.answers, tested.place.local: known})

    def unwind(self, state: Known | None, node: Node, cleanup: BlockId = 0) -> Known | None:
        changed = self.disturbed_by(node)
        return state if state is None or not changed else state.each(lambda doubts: doubted(doubts, changed))

    def disturbed_by(self, node: Node) -> dict[Tested, Span]:
        if not isinstance(node, Running):
            return {}
        if id(node) not in self.disturbed:
            effect = self.summaries.at(self.body, node)
            again = self.summaries.entered_again(self.body, node)
            found = [
                t
                for t in self.all_tested
                if self.lent_change(t, node, effect)
                or self.shared_change(t, node, effect)
                or self.changed_again(t, again.get(t.local, ()), effect)
            ]
            self.disturbed[id(node)] = dict.fromkeys(found, node.span)
        return self.disturbed[id(node)]

    def lent_change(self, tested: Tested, node: Node, effect: Effect) -> bool:
        whole = [place for lent in self.summaries.overwritten(self.body, node) for place in self.aliases(lent)]
        if any(holds(place, tested) for place in whole):
            return not swaps(node)
        given = [op.place for op in node_operands(node) if isinstance(op, Copy | Move) and not op.place.projection]
        given += [node.place] if isinstance(node, Drop) and not node.place.projection else []
        reached = [place for p in given if carries(self.body.locals[p.local]) for place in self.aliases(p)]
        return any(self.filled(tested, effect, len(bare(place)) + 1) for place in reached if holds(place, tested))

    def shared_change(self, tested: Tested, node: Node, effect: Effect) -> bool:
        name = self.shared.get(tested.local)
        if name is None:
            return False
        others = self.summaries.meanwhile(self.body) if isinstance(node, Await) else Effect()
        others = self.summaries.anywhere if isinstance(node, Yield) else others
        borrowed = self.body.locals[tested.local].kind is not Kind.GLOBAL
        return (name in effect.writes and self.filled(tested, effect, 0)) or (
            (borrowed or name in others.writes) and self.filled(tested, others, 0)
        )

    def changed_again(self, tested: Tested, params: Collection[tuple[str, int]], effect: Effect) -> bool:
        whole = any(at - 1 in self.summaries.whole.get(func, ()) for func, at in params)
        return whole or (bool(params) and self.filled(tested, effect, 1))

    def filled(self, tested: Tested, effect: Effect, start: int) -> bool:
        slots = self.summaries.slots(self.body, tested.place)
        last, given = len(slots) - 1, tested.optional and not tested.absent
        return any(
            slot is not None and slot in (effect.empties if given and i == last else effect.stores)
            for i, slot in enumerate(slots)
            if i >= start
        )


class VariantChecker:
    def __init__(self, body: Body, summaries: Summaries, shared: dict[Local, str]) -> None:
        self.body = body
        self.fields = summaries.fields
        self.analysis = ChangedVariants(body, summaries, shared)

    def run(self) -> None:
        if not any(self.analysis.disturbed_by(node) for node in nodes(self.body)):
            return
        entry = solve(self.body, self.analysis)
        for b in reverse_postorder(self.body):
            block = self.body.blocks[b]
            states = states_before(self.body, self.analysis, entry, b)
            for k, node in enumerate([*block.statements, block.terminator]):
                state = states[k]
                if state is not None and state.doubts:
                    self.check(node, state.doubts)

    def changed_by(self, tested: Tested, at: Span) -> tuple[Note, ...]:
        summaries, body = self.analysis.summaries, self.body
        nodes_there = [n for n in nodes(body) if tested in self.analysis.disturbed_by(n) and span_of_node(n) == at]
        start = [name for node in nodes_there for name in summaries.callees(body, node)]
        waiting = [node for node in nodes_there if isinstance(node, Await | Yield)]
        start += [name for node in waiting for name in summaries.running_meanwhile(body, node)]
        return chain_to_store(summaries, start, summaries.slots(body, tested.place))

    def open_at(self, node: Node, doubts: Doubts) -> list[tuple[Tested, list[Doubt]]]:
        believed = self.analysis.believed.get(id(node))
        if believed is not None:
            tested, member = believed
            return [(tested, [d for d in doubts if d.tested == tested and not tested.ruled_out(member, d.others)])]
        read = [found for place in touched(node) for found in self.analysis.tests.chosen_in(place)]
        return [(t, [d for d in doubts if d.tested == t and not t.settled(step, d.others)]) for t, step in read]

    def check(self, node: Node, doubts: Doubts) -> None:
        for tested, open_doubts in self.open_at(node, doubts):
            if open_doubts:
                text = place_text(self.body, tested.place, self.fields)
                at = min((d.span for d in open_doubts), key=lambda s: (s.line, s.col))
                keep = f"keep what it needs of `{text}` in a local before that, or test it in between"
                none = f"write `None` in place of `{text}` where None is meant, or test it again after that"
                raise error_in(
                    span_of_node(node),
                    Code.BORROW_CONFLICT,
                    f"`{text}` may hold another value here than when it was tested",
                    (Note(at, "it can change here"), *self.changed_by(tested, at)),
                    help_only(none if tested.absent else keep),
                )
