from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace

from typethon.middle.intrinsic import Intrinsic
from typethon.middle.types import BOOL, INT, INT_MAX, INT_MIN, Kind, ListT, Type
from typethon.mir.body import (
    Assert,
    Assign,
    Await,
    BinaryOp,
    BlockId,
    Body,
    Call,
    Constant,
    Delete,
    Deref,
    Downcast,
    Drop,
    Fits,
    Goto,
    Index,
    Len,
    Local,
    Lookup,
    Move,
    Operand,
    Place,
    Ref,
    RefKind,
    Rvalue,
    Statement,
    SwitchInt,
    Terminator,
    UnaryOp,
    Use,
    Yield,
    borrow_of,
    lent_to_change,
    node_operands,
    nodes,
    place_type,
)
from typethon.mir.bounds import Atom, Cmp, Cond, Fact, Facts, Guard, Negation, Origin, Rows, Term, Valid
from typethon.mir.dataflow import Liveness, predecessors, solve, states_after, states_before
from typethon.mir.loans import Lent, lenders, reached_from
from typethon.mir.summaries import Summaries

State = Facts | None
Span = tuple[int, int]

WIDEN = 3
MAX_NODES = 4000
NEGATED = {"Lt": "GtE", "GtE": "Lt", "LtE": "Gt", "Gt": "LtE", "Eq": "NotEq", "NotEq": "Eq"}
FLIPPED = {"Gt": "Lt", "GtE": "LtE"}
SUMS = ("Add", "Sub")
FITTING = ("Add", "Sub", "Mult")
ARITY = {"Add": 2, "Sub": 2, "Mult": 2, "FloorDiv": 2, "Index": 2, "USub": 1}


@dataclass
class Plan:
    link: Atom | None = None
    shift: int | None = None
    items: tuple[Fact, ...] = ()
    bounds: Span | None = None
    cond: Cond | None = None
    origin: Origin | None = None
    proved: Guard | None = None


@dataclass
class Shape:
    tracked: set[Local]
    single: dict[Local, Place]
    lent: Lent


def steady(body: Body, origin: dict[Local, Place], writes: Counter[Local]) -> dict[Local, Place]:
    single = {r: p for r, p in origin.items() if writes[r] == 1 and r > body.arg_count}
    while True:
        stable = {
            local
            for local, decl in enumerate(body.locals)
            if decl.ref is None or (local <= body.arg_count and not writes[local]) or local in single
        }
        kept = {r: p for r, p in single.items() if p.local in stable}
        if len(kept) == len(single):
            return kept
        single = kept


def shape(body: Body) -> Shape:
    writes: Counter[Local] = Counter()
    origin: dict[Local, Place] = {}
    escaped = lent_to_change(body.blocks)
    for block in body.blocks:
        for node in [*block.statements, block.terminator]:
            target = node.written
            if target is not None and not target.projection:
                writes[target.local] += 1
            borrowed = borrow_of(node)
            if isinstance(borrowed, Ref) and borrowed.view is None and target is not None and not target.projection:
                origin[target.local] = borrowed.place
    tracked = {
        local
        for local, decl in enumerate(body.locals)
        if decl.ref is None and decl.kind is not Kind.GLOBAL and decl.ty in (INT, BOOL) and local not in escaped
    }
    return Shape(tracked, steady(body, origin, writes), lenders(body.locals, body.blocks))


def combine(op: str, a: Span, b: Span) -> Span | None:
    (al, ah), (bl, bh) = a, b
    if op == "Sub":
        return combine("Add", a, (-bh, -bl))
    if op == "Add":
        return al + bl, ah + bh
    corners: list[int] = []
    if op == "Mult":
        corners = [al * bl, al * bh, ah * bl, ah * bh]
    elif op == "FloorDiv" and bl > 0:
        corners = [al // bl, al // bh, ah // bl, ah // bh]
    elif op == "RShift" and bl >= 0 and bh < 64:
        corners = [al >> bl, al >> bh, ah >> bl, ah >> bh]
    elif op == "Mod" and bl > 0:
        return 0, min(bh - 1, ah) if al >= 0 else bh - 1
    elif op == "BitAnd" and (bl >= 0 or al >= 0):
        return 0, min(bh if bl >= 0 else INT_MAX, ah if al >= 0 else INT_MAX)
    return (min(corners), max(corners)) if corners else None


def ordered(op: str, above: int, below: int) -> bool | None:
    if op == "Lt":
        return True if above <= -1 else False if below <= 0 else None
    return True if above <= 0 else False if below <= -1 else None


def compare(state: Facts, op: str, a: Atom, b: Atom) -> bool | None:
    if op in FLIPPED:
        return compare(state, FLIPPED[op], b, a)
    above, below = state.diff(a, b), state.diff(b, a)
    if op in ("Lt", "LtE"):
        return ordered(op, above, below)
    answer = True if above <= 0 and below <= 0 else False if above <= -1 or below <= -1 else None
    return answer if op == "Eq" or answer is None else not answer


def equals(state: Facts, term: Local) -> list[Local]:
    return [term, *state.twins(term)]


def valid(state: Facts, locals_: Iterable[Local], items: Place) -> bool:
    return any(Valid(local, items) in state.holds for local in locals_)


def length_place(state: Facts, n: Atom) -> Place | None:
    if not isinstance(n[0], int) or n[1]:
        return None
    return next((t for t in state.equal(n[0]) if isinstance(t, Place)), None)


def owner(term: Term) -> Local | None:
    return term.local if isinstance(term, Place) else term


def cited(state: Facts, local: Local) -> bool:
    return any(local in cond.terms() for cond in state.conds.values())


def clipped(state: Facts, op: str, atoms: tuple[Atom, ...], span: Span | None) -> Span | None:
    if span is None:
        return None
    lo, hi = span
    if INT_MIN <= lo and hi <= INT_MAX:
        return span
    return (max(lo, INT_MIN), min(hi, INT_MAX)) if Guard(op, atoms) in state.holds else None


def apart(x: Local, y: Term, low: int, high: int) -> list[Fact]:
    return [] if y in (None, x) else [(x, y, high), (y, x, -low)]


def relations(op: str, x: Local, a: Atom, b: Atom, spans: tuple[Span, Span]) -> list[Fact]:
    (al, ah), (bl, bh) = spans
    if op == "Sub":
        return apart(x, a[0], -bh, -bl)
    return [*apart(x, a[0], bl, bh), *apart(x, b[0], al, ah)]


def origin_of(state: Facts, i: Atom) -> Origin | None:
    head = i[0]
    return state.origins.get(head) if isinstance(head, int) and not i[1] else None


class Ranges:
    backward = False

    def __init__(self, body: Body, summaries: Summaries) -> None:
        self.body = body
        self.fields = summaries.fields
        self.shape = shape(body)
        liveness = Liveness(set(range(len(body.locals))))
        self.live_in = solve(body, liveness)
        self.deaths = self.find_deaths(liveness)
        self.len_roots = self.find_len_roots()
        self.again = self.find_entered_again(summaries)
        self.leading = self.find_leading()

    def find_leading(self) -> set[BlockId]:
        before = predecessors(self.body)
        pending = [b for b, block in enumerate(self.body.blocks) if isinstance(block.terminator, Assert)]
        leading = set(pending)
        while pending:
            fresh = set(before[pending.pop()]) - leading
            leading |= fresh
            pending += fresh
        return leading

    def find_deaths(self, liveness: Liveness) -> dict[int, tuple[Local, ...]]:
        deaths: dict[int, tuple[Local, ...]] = {}
        for b, block in enumerate(self.body.blocks):
            after = states_after(self.body, liveness, self.live_in, b)
            for stmt, live in zip(block.statements, after, strict=False):
                touched = {*stmt.uses, stmt.defined}
                dead = tuple(sorted(t for t in touched if t in self.shape.tracked and t not in live))
                if dead:
                    deaths[id(stmt)] = dead
        return deaths

    def find_len_roots(self) -> set[Local]:
        roots: set[Local] = set()
        for block in self.body.blocks:
            for node in [*block.statements, block.terminator]:
                term = self.length_of(node)
                if term is not None:
                    roots.add(term.local)
        return roots

    def find_entered_again(self, summaries: Summaries) -> dict[int, set[Local]]:
        found = {id(node): set(summaries.entered_again(self.body, node)) for node in nodes(self.body)}
        return {node: changed for node, changed in found.items() if changed}

    def tracks(self, place: Place) -> bool:
        return not place.projection and place.local in self.shape.tracked

    def atom(self, op: Operand) -> Atom | None:
        if isinstance(op, Constant):
            value = op.value
            return (None, int(value)) if isinstance(value, int) and op.ty in (INT, BOOL) else None
        place = op.place
        return (place.local, 0) if self.tracks(place) else None

    def operand_type(self, op: Operand) -> Type:
        return op.ty if isinstance(op, Constant) else self.body.locals[op.place.local].ty

    def canon(self, place: Place) -> Place | None:
        seen: set[Local] = set()
        while place.projection[:1] == (Deref(),) and place.local in self.shape.single and place.local not in seen:
            seen.add(place.local)
            origin = self.shape.single[place.local]
            place = Place(origin.local, (*origin.projection, *place.projection[1:]))
        banned = any(isinstance(p, Index | Downcast) for p in place.projection)
        return None if banned or self.body.locals[place.local].kind is Kind.GLOBAL else place

    def lineage(self, local: Local) -> set[Local]:
        return reached_from(local, self.shape.lent)

    def len_term(self, place: Place) -> Place | None:
        canon = self.canon(place)
        if canon is None or not isinstance(place_type(self.body, canon, self.fields), ListT):
            return None
        return canon

    def referent(self, op: Operand) -> Place | None:
        if isinstance(op, Constant):
            return None
        place = op.place
        return (
            place.project(Deref()) if self.body.locals[place.local].ref is not None and not place.projection else place
        )

    def length_of(self, node: Statement | Terminator) -> Place | None:
        if isinstance(node, Assign) and isinstance(node.rvalue, Len):
            return self.len_term(node.rvalue.place)
        if isinstance(node, Call) and node.callee == Intrinsic.LEN and node.args:
            place = self.referent(node.args[0])
            return None if place is None else self.len_term(place)
        return None

    def bottom(self) -> State:
        return None

    def boundary(self) -> State:
        return Facts()

    def join(self, a: State, b: State) -> State:
        if a is None:
            return None if b is None else replace(b, changes=0)
        if b is None or a is b:
            return a
        wide = a.changes >= WIDEN
        merged = a.join(b, wide)
        if not wide:
            merged = replace(merged, splits=self.splits_of(a, b))
        return a if merged == a else replace(merged, changes=a.changes + 1)

    def splits_of(self, a: Facts, b: Facts) -> dict[Local, dict[int, Rows]]:
        left, right = a.definite(), b.definite()
        found: dict[Local, dict[int, Rows]] = {}
        for v in {*left, *right}:
            if self.body.locals[v].ty != BOOL or left.get(v) == right.get(v):
                continue
            cases: dict[int, Rows] = {}
            for w in (0, 1):
                from_a, from_b = (v not in side or side[v] == w for side in (left, right))
                refined = self.require(a if from_a else b, v, bool(w)) if from_a != from_b else None
                if refined is not None:
                    cases[w] = refined.rows
            if cases:
                found[v] = cases
        return found

    def kill(self, state: Facts, roots: set[Local]) -> Facts:
        if roots.isdisjoint(self.len_roots):
            return state
        for term in state.terms():
            if isinstance(term, Place) and term.local in roots:
                state = state.forget(term)
        return state

    def kill_from(self, state: Facts, local: Local) -> Facts:
        return self.kill(state, self.lineage(local))

    def forget_lens(self, state: Facts) -> Facts:
        for term in state.terms():
            if isinstance(term, Place):
                state = state.forget(term)
        return state

    def effects(self, state: Facts, node: Statement | Terminator) -> Facts:
        state = self.kill(state, self.again.get(id(node), set()))
        for op in node_operands(node):
            if isinstance(op, Constant):
                continue
            if isinstance(op, Move) or (
                not op.place.projection and self.body.locals[op.place.local].ref is RefKind.MUT
            ):
                state = self.kill_from(state, op.place.local)
        return state

    def written(self, state: Facts, place: Place, always: bool) -> Facts:
        if not always and any(isinstance(p, Index) for p in place.projection):
            return state
        return self.kill(state, self.lineage(place.local) if place.projection else {place.local})

    def transfer(self, state: State, node: Statement | Terminator) -> State:
        if state is None:
            return None
        state = self.effects(state, node)
        if isinstance(node, Assign):
            state = self.assign(state, node)
        elif isinstance(node, Call | Await):
            state = self.settle(state, node)
        elif isinstance(node, Drop | Delete):
            state = self.written(state, node.place, True)
        elif isinstance(node, Yield):
            state = self.forget_lens(state)
        for local in self.deaths.get(id(node), ()):
            if not cited(state, local):
                state = state.forget(local)
        return state

    def unwind(self, state: State, node: Terminator, cleanup: BlockId) -> State:
        left = None if state is None or cleanup not in self.leading else self.effects(state, node)
        if left is None:
            return None
        return self.prune(self.forget_lens(left) if isinstance(node, Yield | Await) else left, cleanup)

    def assign(self, state: Facts, stmt: Assign) -> Facts:
        place, rv = stmt.place, stmt.rvalue
        if isinstance(rv, Ref | Lookup) and rv.kind is RefKind.MUT:
            state = self.kill_from(state, rv.place.local)
        if self.tracks(place):
            return self.apply(state, place.local, self.derive(state, place.local, rv))
        return self.written(state, place, False)

    def settle(self, state: Facts, node: Call | Await) -> Facts:
        if isinstance(node, Await):
            state = self.forget_lens(state)
        dest = node.destination
        if dest is None:
            return state
        if not self.tracks(dest):
            return self.written(state, dest, False)
        term = self.length_of(node)
        if term is not None:
            return self.apply(state, dest.local, Plan(link=(term, 0), items=((None, term, 0),)))
        counted = isinstance(node, Call) and node.callee == Intrinsic.LEN
        return self.apply(state, dest.local, Plan(bounds=(0, INT_MAX)) if counted else Plan())

    def apply(self, state: Facts, x: Local, plan: Plan) -> Facts:
        if plan.link == (x, 0):
            return state
        if plan.shift is not None:
            new = state.shift(x, plan.shift)
        else:
            new = state.forget(x)
            if plan.link is not None:
                new = new.define(x, *plan.link)
            new = new.with_facts(plan.items)
        bounds = plan.bounds or ((0, 1) if self.body.locals[x].ty == BOOL else None)
        if bounds is not None:
            new = new.interval(x, *bounds)
        if plan.cond is not None and x not in plan.cond.terms():
            new = replace(new, conds={**new.conds, x: plan.cond})
        if plan.proved is not None and x not in plan.proved.terms():
            new = self.granted(new, plan.proved) or new
        if plan.origin is not None:
            new = replace(new, origins={**new.origins, x: plan.origin})
        return new

    def derive(self, state: Facts, x: Local, rv: Rvalue) -> Plan:
        if isinstance(rv, Use):
            atom = self.atom(rv.operand)
            exact = self.body.locals[x].ty != BOOL or self.operand_type(rv.operand) == BOOL
            return Plan(link=atom) if atom is not None and exact else Plan()
        if isinstance(rv, BinaryOp):
            return self.binary(state, x, rv)
        if isinstance(rv, UnaryOp):
            return self.unary(state, rv)
        if isinstance(rv, Len):
            term = self.len_term(rv.place)
            return Plan(bounds=(0, INT_MAX)) if term is None else Plan(link=(term, 0), items=((None, term, 0),))
        if isinstance(rv, Fits):
            return self.fit(state, rv)
        return Plan()

    def unary(self, state: Facts, rv: UnaryOp) -> Plan:
        atom = self.atom(rv.operand)
        if atom is None:
            return Plan()
        lo, hi = state.span(atom)
        if rv.op == "Not":
            local = atom[0]
            if not isinstance(local, int) or self.body.locals[local].ty != BOOL:
                return Plan()
            return Plan(bounds=(1 - hi, 1 - lo), cond=Negation(local))
        if rv.op == "USub" and lo > INT_MIN:
            return Plan(bounds=(-hi, -lo))
        return Plan(bounds=(-hi - 1, -lo - 1)) if rv.op == "Invert" else Plan()

    def binary(self, state: Facts, x: Local, rv: BinaryOp) -> Plan:
        left, right = self.atom(rv.left), self.atom(rv.right)
        if left is None or right is None:
            return Plan()
        if rv.op in NEGATED:
            return self.compared(state, rv.op, left, right)
        if rv.op == "IndexFrom":
            return self.wrapped(state, x, left, right)
        spans = (state.span(left), state.span(right))
        span = combine(rv.op, *spans)
        if rv.op in FITTING:
            span = clipped(state, rv.op, (left, right), span)
        if span is None:
            return Plan()
        if rv.op in SUMS:
            return self.sums(x, rv.op, (left, right), (span, spans))
        return Plan(bounds=span)

    def compared(self, state: Facts, op: str, a: Atom, b: Atom) -> Plan:
        verdict = compare(state, op, a, b)
        if verdict is None:
            return Plan(bounds=(0, 1), cond=Cmp(op, a, b))
        return Plan(bounds=(int(verdict), int(verdict)))

    def sums(self, x: Local, op: str, atoms: tuple[Atom, Atom], found: tuple[Span, tuple[Span, Span]]) -> Plan:
        a, b = atoms
        span, spans = found
        link: Atom | None = None
        if b[0] is None:
            step = b[1] if op == "Add" else -b[1]
            link = (a[0], a[1] + step)
        elif a[0] is None and op == "Add":
            link = (b[0], b[1] + a[1])
        if link is not None and link[0] == x:
            return Plan(shift=link[1])
        return Plan(link=link, items=() if link else tuple(relations(op, x, a, b, spans)), bounds=span)

    def wrapped(self, state: Facts, x: Local, a: Atom, n: Atom) -> Plan:
        if state.low(a) >= 0:
            return Plan(link=a)
        items, head = length_place(state, n), a[0]
        if items is not None and isinstance(head, int) and not a[1] and valid(state, equals(state, head), items):
            return Plan(items=((None, x, 0), (x, items, -1)))
        near = [e for e in equals(state, head) if e != x] if isinstance(head, int) and not a[1] else []
        if items is None or not near:
            return Plan()
        return Plan(origin=Origin(tuple(near), items))

    def fit(self, state: Facts, rv: Fits) -> Plan:
        atoms = tuple(a for a in (self.atom(op) for op in rv.operands) if a is not None)
        if rv.op in ("Stack", "Open") or len(atoms) != len(rv.operands):
            return Plan(bounds=(0, 1))
        if self.proved(state, rv.op, atoms):
            return Plan(bounds=(1, 1), proved=Guard(rv.op, atoms))
        return Plan(bounds=(0, 1), cond=Guard(rv.op, atoms))

    def proved(self, state: Facts, op: str, atoms: tuple[Atom, ...]) -> bool:
        if Guard(op, atoms) in state.holds:
            return True
        if len(atoms) != ARITY.get(op):
            return False
        if op in FITTING:
            span = combine(op, state.span(atoms[0]), state.span(atoms[1]))
            return span is not None and INT_MIN <= span[0] and span[1] <= INT_MAX
        if op == "FloorDiv":
            a, b = atoms
            return state.low(a) > INT_MIN or state.high(b) < -1 or state.low(b) >= 0
        if op == "USub":
            return state.low(atoms[0]) > INT_MIN
        return op == "Index" and self.index_proved(state, atoms[0], atoms[1])

    def index_proved(self, state: Facts, i: Atom, n: Atom) -> bool:
        if state.low(i) >= 0 and state.diff(i, n) <= -1:
            return True
        origin = origin_of(state, i)
        if origin is None or length_place(state, n) != origin.items:
            return False
        return valid(state, origin.locals, origin.items)

    def require(self, state: Facts, local: Local, value: bool) -> Facts | None:
        want: Atom = (None, int(value))
        step = state.assume((local, 0), want, 0)
        step = None if step is None else step.assume(want, (local, 0), 0)
        if step is None:
            return None
        known = state.splits.get(local, {}).get(int(value))
        if known is not None:
            step = step.meet(known)
        return self.consequence(step, state.conds.get(local), value)

    def consequence(self, state: Facts, cond: Cond | None, value: bool) -> Facts | None:
        if isinstance(cond, Cmp):
            return self.constrain(state, cond, value)
        if isinstance(cond, Negation):
            return self.require(state, cond.local, not value)
        if isinstance(cond, Guard) and value:
            return self.granted(state, cond)
        return state

    def constrain(self, state: Facts, cmp: Cmp, value: bool) -> Facts | None:
        op = cmp.op if value else NEGATED[cmp.op]
        a, b = cmp.left, cmp.right
        if op in FLIPPED:
            a, b, op = b, a, FLIPPED[op]
        if op == "Lt":
            return state.assume(a, b, -1)
        if op == "LtE":
            return state.assume(a, b, 0)
        if op != "Eq":
            return state
        step = state.assume(a, b, 0)
        return None if step is None else step.assume(b, a, 0)

    def granted(self, state: Facts, guard: Guard) -> Facts | None:
        done = replace(state, holds=state.holds | {guard})
        if guard.op != "Index":
            return done
        i, n = guard.operands
        if done.low(n) < 0:
            return done
        step = done.assume((None, 0), i, 0)
        step = None if step is None else step.assume(i, n, -1)
        origin = origin_of(done, i)
        if step is None or origin is None or length_place(done, n) != origin.items:
            return step
        return replace(step, holds=step.holds | {Valid(e, origin.items) for e in origin.locals})

    def branch(self, state: Facts, discr: Operand, value: bool) -> Facts | None:
        if isinstance(discr, Constant):
            known = discr.value
            return None if isinstance(known, int) and bool(known) != value else state
        atom = self.atom(discr)
        local = None if atom is None else atom[0]
        if not isinstance(local, int) or (value and self.body.locals[local].ty != BOOL):
            return state
        return self.require(state, local, value)

    def prune(self, state: Facts, succ: BlockId) -> Facts:
        live = self.live_in[succ]
        dead = [t for t in state.terms() if owner(t) is not None and owner(t) not in live]
        for term in dead:
            if term in state.conds:
                state = state.forget(term)
        kept = {t for cond in state.conds.values() for t in cond.terms()}
        for term in dead:
            if term not in kept:
                state = state.forget(term)
        return state

    def refine(self, state: State, term: Terminator, succ: BlockId) -> State:
        if state is None or succ not in self.leading:
            return None
        step: Facts | None = state
        if isinstance(term, SwitchInt) and term.then != term.orelse:
            step = self.branch(state, term.discr, succ == term.then)
        elif isinstance(term, Assert):
            step = self.branch(state, term.cond, True)
        return None if step is None else self.prune(step, succ)

    def proves(self, state: Facts, cond: Operand) -> bool:
        atom = self.atom(cond)
        return atom is not None and state.low(atom) >= 1

    def run(self) -> None:
        results = solve(self.body, self)
        for b, block in enumerate(self.body.blocks):
            term = block.terminator
            if results[b] is None or not isinstance(term, Assert):
                continue
            before = states_before(self.body, self, results, b)[-1]
            if before is not None and self.proves(before, term.cond):
                block.terminator = Goto(term.target)


def remove_proved_checks(bodies: list[Body], summaries: Summaries) -> None:
    for body in bodies:
        checked = any(isinstance(block.terminator, Assert) for block in body.blocks)
        if checked and sum(len(block.statements) + 1 for block in body.blocks) <= MAX_NODES:
            Ranges(body, summaries).run()
