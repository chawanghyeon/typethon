from collections.abc import Collection
from dataclasses import dataclass, field, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    CompileError,
    Diagnostic,
    Diagnostics,
    Fix,
    Note,
    Span,
    error_in,
    help_only,
    readonly_fix,
    readonly_value,
)
from typethon.middle.modes import Wanted
from typethon.middle.program import FIELD_LOCAL, FnDef, Intrinsic, Program, RefMode, shown_name
from typethon.middle.types import (
    ClassT,
    CoroT,
    Fields,
    FnT,
    IterT,
    Kind,
    Mode,
    Type,
    copy_call,
    holds_loans,
    holds_views,
    immutable,
)
from typethon.mir.body import (
    Assert,
    Assign,
    Await,
    BlockId,
    Body,
    Call,
    ClassTest,
    Copy,
    Delete,
    Deref,
    Downcast,
    Drop,
    Field,
    Index,
    Keep,
    Len,
    Local,
    LocalDecl,
    Lookup,
    MissingReturn,
    Move,
    Operand,
    Place,
    Ref,
    RefKind,
    Statement,
    SwitchInt,
    Terminator,
    Yield,
    borrow_of,
    defined,
    is_reference,
    movable,
    moves_part,
    moves_whole,
    narrowed_whole,
    node_operands,
    place_type,
    rvalue_operands,
    written,
)
from typethon.mir.conflicts import (
    CHANGES,
    READS,
    STORES,
    Access,
    conflict_text,
    copy_fix,
    effect_conflict,
    holder_fix,
    inout_fix,
    run_again,
)
from typethon.mir.dataflow import Liveness, join_reached, reverse_postorder, solve, states_after, states_before
from typethon.mir.effects import (
    Effect,
    Effects,
    Node,
    Roots,
    Running,
    assigns,
    handed_params,
    nodes,
    passes_on,
    results,
)
from typethon.mir.loans import Loan, contains, inside_item, nested, overlaps, place_text, through_reference
from typethon.mir.stoppers import open_end, stoppers_named
from typethon.mir.variants import VariantChecker


@dataclass(frozen=True)
class Reason:
    code: Code
    text: str
    notes: tuple[Note, ...] = ()
    fix: Fix | None = None


UNASSIGNED = Reason(Code.UNBOUND_VARIABLE, "is used before it is assigned")


@dataclass(frozen=True)
class Unset:
    unassigned: int
    moved: dict[Local, Reason]
    parts: dict[Place, Reason] = field(default_factory=dict)

    def reason(self, local: Local) -> Reason | None:
        return self.moved.get(local) or (UNASSIGNED if self.unassigned >> local & 1 else None)


Uninit = Unset | None


def merged_unset(a: Unset, b: Unset) -> Unset:
    known = a.unassigned | sum(1 << local for local in a.moved)
    moved = {**{k: v for k, v in b.moved.items() if not known >> k & 1}, **a.moved}
    return Unset(a.unassigned | (b.unassigned & ~known), moved, {**b.parts, **a.parts})


REORDERING = (Intrinsic.SORT, Intrinsic.SORT_BY, Intrinsic.REVERSE)
TRACKED_UNINIT = (Kind.LOCAL, Kind.LOOP, Kind.BORROW, Kind.VIEW, Kind.GATHER)
DELETED_BY_EXCEPT = "is used after CPython deleted it on leaving the `except` block"


MOVING = (Assign, Call, Await, Yield)


def moved_reason(op: Move, t: Type, text: str, span: Span) -> Reason:
    fix = copy_fix(copy_call(t, text), op.span, "keep a copy")
    return Reason(Code.MOVED_VALUE, "is used after it was moved", (Note(op.span or span, "moved here"),), fix)


class MaybeUninit:
    backward = False

    def __init__(self, body: Body, fields: Fields) -> None:
        self.body = body
        self.fields = fields

    def bottom(self) -> Uninit:
        return None

    def boundary(self) -> Uninit:
        return Unset(sum(1 << i for i, d in enumerate(self.body.locals) if d.kind in TRACKED_UNINIT), {})

    def join(self, a: Uninit, b: Uninit) -> Uninit:
        return join_reached(a, b, merged_unset)

    def moved(self, ops: list[Operand], span: Span) -> dict[Local, Reason]:
        out: dict[Local, Reason] = {}
        for op in ops:
            if isinstance(op, Move) and moves_whole(self.body, op.place) and self.body.locals[op.place.local].name:
                decl = self.body.locals[op.place.local]
                out[op.place.local] = moved_reason(op, decl.ty, decl.name or "it", span)
        return out

    def moved_parts(self, ops: list[Operand], span: Span) -> dict[Place, Reason]:
        out: dict[Place, Reason] = {}
        for op in ops:
            if isinstance(op, Move) and moves_part(self.body, op.place, self.fields):
                t, text = place_type(self.body, op.place, self.fields), place_text(self.body, op.place, self.fields)
                out[op.place] = moved_reason(op, t, text, span)
        return out

    def transfer(self, state: Uninit, node: Statement | Terminator) -> Uninit:
        return self.with_parts(self.effect(state, node, defined(node)), node, written(node))

    def with_parts(self, state: Uninit, node: Statement | Terminator, target: Place | None) -> Uninit:
        if state is None or not isinstance(node, MOVING):
            return state
        parts = {**state.parts, **self.moved_parts(node_operands(node), node.span)}
        if target is not None:
            parts = {place: reason for place, reason in parts.items() if not nested(target, place)}
        return state if parts == state.parts else replace(state, parts=parts)

    def unwind(self, state: Uninit, node: Terminator, cleanup: BlockId) -> Uninit:
        return self.with_parts(self.effect(state, node, None), node, None)

    def effect(self, state: Uninit, node: Statement | Terminator, local: Local | None) -> Uninit:
        if state is not None and isinstance(node, Delete):
            how = "is used after `del` removed it" if node.explicit else DELETED_BY_EXCEPT
            reason = Reason(Code.UNBOUND_VARIABLE, how, (Note(node.span, "deleted here"),))
            return Unset(state.unassigned, {**state.moved, node.place.local: reason}, state.parts)
        if state is None or not isinstance(node, Assign | Call | Await):
            return state
        moved = self.moved(node_operands(node), node.span)
        cleared = sum(1 << m for m in moved) | (0 if local is None else 1 << local)
        if not moved and not (state.unassigned & cleared or local in state.moved):
            return state
        kept = {k: v for k, v in state.moved.items() if k != local} if local in state.moved else state.moved
        if local is not None:
            moved.pop(local, None)
        return Unset(state.unassigned & ~cleared, {**kept, **moved} if moved else kept, state.parts)


Kept = frozenset[tuple[int, Local]]


@dataclass
class Keeping:
    iterators: set[Local]
    results: set[Local]
    activated: dict[int, int]
    resting: dict[int, int]
    waiting: set[Local]
    roots: dict[str, Roots]
    views: set[Local]
    buffers: set[int]
    closing: set[Local]


HELD_VALUE = Field("val")
BORROWED_ITEMS = "its items belong to the lists it borrows from"


def let_go(node: Node) -> set[Local]:
    if isinstance(node, Drop):
        return set() if node.place.projection else {node.place.local}
    return {op.place.local for op in node_operands(node) if isinstance(op, Move) and not op.place.projection}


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
        self.buffers, self.closing = keeping.buffers, keeping.closing
        self.resting, self.waiting = keeping.resting, keeping.waiting
        self.loans = loans
        self.live_after = live_after
        self.live_in = live_in

    def iterator(self, place: Place) -> bool:
        return place.local in self.views or (not place.projection and place.local in self.iterators)

    def kept(self, node: Statement | Terminator) -> list[Operand]:
        operands = node_operands(node)
        if isinstance(node, Call) and node.callee is Intrinsic.SORTED_BY:
            return operands[1:2]
        roots = self.roots.get(node.callee.name) if isinstance(node, Call) and isinstance(node.callee, FnDef) else None
        return operands if roots is None else [op for i, op in enumerate(operands) if i in roots.params]

    def captured(self, state: Kept, node: Statement | Terminator) -> set[tuple[int, Local]]:
        made = written(node)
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
        return holder in self.views and held in self.buffers

    def bottom(self) -> Kept:
        return frozenset()

    def boundary(self) -> Kept:
        return frozenset()

    def join(self, a: Kept, b: Kept) -> Kept:
        return a | b

    def transfer(self, state: Kept, node: Statement | Terminator) -> Kept:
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
        ended = {defined(node), *(let_go(node) & self.closing)}
        state = frozenset(pair for pair in state if pair[1] not in ended)
        state = state | inherited
        state = state | {(loan.id, loan.holder) for loan in loans}
        live = self.live_after[id(node)]
        return frozenset(pair for pair in state if pair[1] in live)

    def unwind(self, state: Kept, node: Terminator, cleanup: BlockId) -> Kept:
        live = self.live_in[cleanup]
        return frozenset(pair for pair in self.transfer(state, node) if pair[1] in live)


class BorrowChecker:
    def __init__(self, body: Body, fields: Fields, effects: Effects) -> None:
        self.body = body
        self.fields = fields
        self.effects = effects
        self.finished = False
        self.postponed: list[CompileError] = []
        self.wanted = Wanted()
        self.returning = results(body)
        self.receiver: Local | None = None
        self.viewing = effects.prog.funcs[body.name].viewing if body.name in effects.prog.funcs else False
        self.reordering = {
            block.terminator.id
            for block in body.blocks
            if isinstance(block.terminator, Call) and block.terminator.callee in REORDERING
        }
        calls = [block.terminator for block in body.blocks if isinstance(block.terminator, Call | Await)]
        self.lent_by = {call.destination.local: call for call in calls if call.destination and self.lending(call)}
        self.own_globals()
        self.shared = {
            i: d.text for i, d in enumerate(body.locals) if d.kind is Kind.GLOBAL and d.text in effects.changed
        }
        params = effects.prog.funcs[body.name].params
        self.shared |= {
            i: body.locals[i].text for i, p in enumerate(params, 1) if (body.name, p.name) in effects.awaited
        }
        self.loans: list[Loan] = []
        by_stmt: dict[int, list[Loan]] = {}
        for block in body.blocks:
            by_stmt[id(block.terminator)] = self.lent_globals(block.terminator)
            for stmt in block.statements:
                rv = borrow_of(stmt)
                if rv is not None and isinstance(stmt, Assign):
                    loan = Loan(len(self.loans), rv.place, rv.kind, stmt.place.local, rv.call)
                    self.loans.append(loan)
                    by_stmt[id(stmt)] = [loan]
                elif isinstance(stmt, Keep):
                    self.loans.append(Loan(len(self.loans), stmt.place, RefKind.SHARED, stmt.holder, None))
                    by_stmt[id(stmt)] = [self.loans[-1]]
        self.share_borrows()
        activated: dict[int, int] = {}
        self.resting: dict[int, int] = {}
        for loan in [loan for loan in self.loans if loan.two_phase]:
            activated[loan.id] = activated[len(self.loans) + 1] = len(self.loans)
            self.resting[loan.id] = len(self.loans) + 1
            self.loans += [replace(loan, id=activated[loan.id], call=None), replace(loan, id=self.resting[loan.id])]
        self.uninit_analysis = MaybeUninit(body, fields)
        self.iterators = {i for i, d in enumerate(body.locals) if (holds_loans(d.ty) and d.ref is None) or d.shallow}
        self.views = {i for i, d in enumerate(body.locals) if d.shallow}
        self.closing = effects.closing_locals(body, effects.closing)
        refs = {i for i, d in enumerate(body.locals) if d.ref is not None}
        self.live_analysis = Liveness(refs | self.iterators, self.closing)
        self.uninit = solve(body, self.uninit_analysis)
        self.live = solve(body, self.live_analysis)
        self.after = self.live_after()
        self.loan_analysis = ReachingLoans(
            by_stmt,
            self.after,
            self.live,
            Keeping(
                self.iterators,
                set(self.lent_by),
                activated,
                self.resting,
                {i for i, d in enumerate(body.locals) if d.kind is Kind.UPDATE},
                effects.roots | effects.lending,
                self.views,
                {loan.id for loan in self.loans if loan.place.local in self.views},
                self.closing,
            ),
        )
        self.reach = solve(body, self.loan_analysis)

    def share_borrows(self) -> None:
        held = 0
        while held < len(self.shared):
            held = len(self.shared)
            for loan in self.loans:
                if loan.place.local in self.shared and self.body.locals[loan.holder].ref is not None:
                    self.shared.setdefault(loan.holder, self.shared[loan.place.local])
        for node in nodes(self.body) if self.shared else []:
            func = self.effects.made_coroutine(node)
            for op, p in zip(node_operands(node), [] if func is None else func.params, strict=False):
                if func is not None and isinstance(op, Copy) and self.lends_shared(op.place):
                    self.wanted.shared.add((func.name, p.name))

    def lends_shared(self, place: Place) -> bool:
        return place.local in self.shared and is_reference(self.body, place)

    def lender_of(self, node: Statement | Terminator) -> str | None:
        if isinstance(node, Await):
            return self.effects.awaited_lender(self.body, node)
        if not isinstance(node, Call) or not isinstance(node.callee, FnDef) or node.destination is None:
            return None
        return None if self.effects.prog.funcs[node.callee.name].coroutine else node.callee.name

    def lending(self, node: Statement | Terminator) -> RefMode | None:
        lender = self.lender_of(node)
        func = None if lender is None else self.effects.prog.funcs[lender]
        lends = RefMode.READ if func is not None and func.viewing else RefMode.NEVER if func is None else func.lends
        return None if lends is RefMode.NEVER else lends

    def site_of(self, node: Call | Await) -> Span:
        if isinstance(node, Call):
            return node.span
        return next((call.span for call in self.made_calls() if call.destination == node.future), node.span)

    def own_globals(self) -> None:
        held = {d.text for d in self.body.locals if d.kind is Kind.GLOBAL}
        for block in self.body.blocks:
            if self.lending(block.terminator) is None:
                continue
            for name in sorted(self.reached(block.terminator) - held):
                held.add(name)
                self.body.locals.append(LocalDecl(self.effects.types[name], Kind.GLOBAL, name, name, RefKind.SHARED))

    def reached(self, node: Statement | Terminator) -> set[str]:
        lender = self.lender_of(node)
        assert lender is not None
        return self.effects.roots.get(lender, Roots()).names & self.effects.changed

    def lent_globals(self, node: Statement | Terminator) -> list[Loan]:
        lends = self.lending(node)
        if lends is None or not isinstance(node, Call | Await) or node.destination is None:
            return []
        reached = self.reached(node)
        kind = RefKind.MUT if lends is RefMode.CHANGE else RefKind.SHARED
        found = []
        for i, decl in enumerate(self.body.locals):
            if decl.kind is Kind.GLOBAL and decl.text in reached:
                found.append(Loan(len(self.loans), Place(i, (Deref(),)), kind, node.destination.local, None))
                self.loans.append(found[-1])
        return found

    def live_after(self) -> dict[int, frozenset[Local]]:
        after: dict[int, frozenset[Local]] = {}
        for b, block in enumerate(self.body.blocks):
            states = states_after(self.body, self.live_analysis, self.live, b)
            for node, live in zip([*block.statements, block.terminator], states, strict=True):
                after[id(node)] = live
        return after

    def active(self, kept: Kept, live: frozenset[Local]) -> list[Loan]:
        keepers: dict[int, list[Local]] = {}
        for loan_id, keeper in sorted(kept):
            if keeper in live:
                keepers.setdefault(loan_id, []).append(keeper)
        return [
            replace(self.loans[i], holder=self.blamed(self.loans[i], k), keepers=tuple(k))
            for i, k in sorted(keepers.items())
        ]

    def blamed(self, loan: Loan, keepers: list[Local]) -> Local:
        named = [k for k in keepers if self.body.locals[k].name]
        iterating = [k for k in keepers if isinstance(self.body.locals[k].ty, IterT | CoroT)]
        if loan.holder in keepers or not named + iterating:
            return loan.holder
        return (named or iterating)[0]

    def run(self) -> None:
        for b in reverse_postorder(self.body):
            block = self.body.blocks[b]
            if self.uninit[b] is None:
                continue
            uninit = states_before(self.body, self.uninit_analysis, self.uninit, b)
            live = states_before(self.body, self.live_analysis, self.live, b)
            reach = states_before(self.body, self.loan_analysis, self.reach, b)
            for k, stmt in enumerate([*block.statements, block.terminator]):
                state = uninit[k]
                assert state is not None
                try:
                    self.check(stmt, state, self.active(reach[k], live[k]))
                except CompileError:
                    self.wanted.passed |= self.given_to(stmt)
                    self.want_named(stmt)
                    raise
        if self.postponed:
            raise self.postponed[0]

    def made_calls(self) -> list[Call]:
        return [block.terminator for block in self.body.blocks if isinstance(block.terminator, Call)]

    def given_to(self, node: Statement | Terminator) -> set[tuple[str, int]]:
        return {
            (call.callee.name, i)
            for call in self.made_calls()
            for i, op in enumerate(call.args)
            if isinstance(call.callee, FnDef) and isinstance(op, Move) and (call is node or op.place == written(node))
        }

    def hands_on(self, s: Assign, reached: set[Local]) -> bool:
        given = {op.place.local for op in rvalue_operands(s.rvalue) if isinstance(op, Move)}
        return passes_on(s.rvalue) and bool(given & reached) and set(s.place.projection) <= {HELD_VALUE}

    def want_borrows(self, local: Local) -> None:
        for s in assigns(self.body):
            moves = [op for op in rvalue_operands(s.rvalue) if isinstance(op, Move) and op.place == Place(local)]
            if moves:
                self.want_named(s)
                self.wanted.reread |= {op.span for op in moves if op.span is not None and self.stored_from(s)}

    def stored_from(self, s: Assign) -> bool:
        reached = self.reached_from(s)
        if any((self.body.locals[local].name or "").startswith(FIELD_LOCAL) for local in reached):
            return True
        for node in nodes(self.body):
            stores = isinstance(node, Call) and node.callee in (Intrinsic.DICT_SET, Intrinsic.APPEND)
            stores = stores or (isinstance(node, Assign) and bool(node.place.projection))
            if stores and any(isinstance(op, Move) and op.place.local in reached for op in node_operands(node)):
                return True
        return False

    def reached_from(self, s: Assign) -> set[Local]:
        if not passes_on(s.rvalue) or not set(s.place.projection) <= {HELD_VALUE}:
            return set()
        reached, size = {s.place.local}, 0
        while size < len(reached):
            size = len(reached)
            reached |= {other.place.local for other in assigns(self.body) if self.hands_on(other, reached)}
        return reached

    def want_named(self, node: Statement | Terminator) -> None:
        locals_of = [self.body.locals[local] for local in self.reached_from(node)] if isinstance(node, Assign) else []
        self.wanted.borrowing |= {(self.body.name, d.name) for d in locals_of if d.kind is Kind.LOCAL and d.name}

    def name(self, local: Local) -> str:
        return self.body.locals[local].text

    def check(self, stmt: Statement | Terminator, uninit: Unset, loans: list[Loan]) -> None:
        loans, held = self.apart(stmt, loans), loans
        self.check_reentry(stmt, held)
        if self.shared:
            self.check_effects(stmt, [loan for loan in loans if loan.place.local in self.shared])
        if isinstance(stmt, Await | Yield):
            self.check_suspension(stmt, loans)
        if isinstance(stmt, Assign):
            self.check_assign(stmt, uninit, loans)
        elif isinstance(stmt, Keep):
            self.check_keep(stmt, uninit, loans)
        elif isinstance(stmt, Drop | Delete):
            self.check_ending(stmt, loans)
            self.write(stmt.place, uninit, loans, stmt.span)
        elif isinstance(stmt, MissingReturn):
            raise open_end(self.effects.prog.funcs[self.body.name], stmt)
        elif isinstance(stmt, Call | Await):
            self.check_call(stmt, uninit, loans)
        elif isinstance(stmt, SwitchInt | Assert | Yield):
            for op in node_operands(stmt):
                self.operand(op, uninit, loans, stmt.span)

    def check_ending(self, stmt: Drop | Delete, loans: list[Loan]) -> None:
        func = self.effects.prog.funcs[self.body.name]
        ends = isinstance(stmt, Drop) and func.viewing and any(n.place.local == stmt.place.local for n in loans)
        if ends and self.body.locals[stmt.place.local].kind is not Kind.TEMP:
            raise error_in(
                stmt.span,
                Code.BORROW_CONFLICT,
                f"`{func.name}` returns items of `{self.name(stmt.place.local)}`, which ends with the function",
                fix=help_only("return a list of `copy.deepcopy` of each item, or the whole list"),
            )

    def check_keep(self, stmt: Keep, uninit: Unset, loans: list[Loan]) -> None:
        item = self.body.locals[stmt.place.local]
        if item.ref is RefKind.MUT:
            raise error_in(
                stmt.span,
                Code.BORROWED_MUTATION,
                f"`{item.text}` is changed in this function, so a list cannot keep it as it is",
                fix=help_only("collect a copy of it, such as `copy.deepcopy(...)`"),
            )
        self.use(stmt.place, Access.SHARED, uninit, loans, stmt.span)

    def check_suspension(self, stmt: Await | Yield, loans: list[Loan]) -> None:
        for loan in loans:
            holder = self.body.locals[loan.holder]
            if holder.shallow:
                where = "await" if isinstance(stmt, Await) else "yield"
                raise error_in(
                    stmt.span,
                    Code.BORROW_CONFLICT,
                    f"`{holder.text}` borrows items of other lists, which can change while this `{where}` waits",
                    fix=help_only(f"use `{holder.text}` before the `{where}`, or collect copies"),
                )

    def check_effects(self, stmt: Statement | Terminator, loans: list[Loan]) -> None:
        if not loans or not isinstance(stmt, Running):
            return
        waits = isinstance(stmt, Await | Yield)
        effect = self.effects.at(self.body, stmt)
        if self.lending(stmt) is RefMode.CHANGE:
            effect.writes |= self.reached(stmt)
        for loan in loans:
            name = self.shared[loan.place.local]
            if (waits and not self.outlives(stmt, loan)) or self.reaches(effect, loan, name):
                verb = "changes" if name in effect.writes else "reads"
                raise error_in(
                    stmt.span, Code.BORROW_CONFLICT, *effect_conflict(name, stmt, f"{self.ending(stmt)} {verb}")
                )

    def ending(self, stmt: Statement | Terminator) -> str:
        dropped = place_type(self.body, stmt.place, self.fields) if isinstance(stmt, Drop) else None
        finalized = dropped is not None and self.effects.finalizers(dropped)
        return "the `__del__` of an object that ends here" if finalized else "this call"

    def reaches(self, effect: Effect, loan: Loan, name: str) -> bool:
        return name in effect.writes or (loan.kind is RefKind.MUT and name in effect.reads)

    def outlives(self, stmt: Statement | Terminator, loan: Loan) -> bool:
        whole = ("", self.shared[loan.place.local]) not in self.effects.anywhere.stores
        return (
            isinstance(stmt, Await)
            and whole
            and self.effects.steady(self.body, loan.place)
            and all(self.points_at_whole(keeper) for keeper in loan.keepers)
        )

    def points_at_whole(self, keeper: Local) -> bool:
        waiting = isinstance(self.body.locals[keeper].ty, CoroT)
        return waiting or (keeper in self.shared and keeper not in self.lent_by)

    def apart(self, stmt: Statement | Terminator, loans: list[Loan]) -> list[Loan]:
        named = [loan for loan in loans if self.body.locals[loan.holder].kind is Kind.NAMED]
        if not named:
            return loans
        others = [loan for loan in loans if loan not in named]
        self.check_rebinding(stmt, named, others)
        return others

    def check_rebinding(self, stmt: Statement | Terminator, named: list[Loan], loans: list[Loan]) -> None:
        if not isinstance(stmt, Assign | Call | Drop | Await):
            return
        effect, replaced = self.effects.stores_at(self.body, stmt), self.effects.replaced(self.body, stmt)
        for loan in named:
            lent = any(other.kind is RefKind.MUT and overlaps(other.place, loan.place) for other in loans)
            reached = lent or self.shared.get(loan.place.local) in effect.writes
            stored = reached and self.effects.refilled(self.body, loan.place, effect.stores)
            waited = isinstance(stmt, Await) and self.effects.changed_meanwhile(self.body, loan.place)
            if stored or waited or any(contains(place, loan.place) for place in replaced):
                text = place_text(self.body, loan.place, self.fields)
                raise error_in(
                    stmt.span,
                    Code.BORROW_CONFLICT,
                    f"this gives `{text}` another value while this statement still uses the one it holds",
                    fix=help_only("work out the index, key or value in a local first"),
                )

    def check_reentry(self, stmt: Statement | Terminator, loans: list[Loan]) -> None:
        captured = self.effects.captured.get(self.body.name, {})
        held = [loan for loan in loans if loan.place.local in captured and not self.handed_over(stmt, loan)]
        if not held or not isinstance(stmt, Call | Drop):
            return
        run = self.effects.reached_calls(self.effects.callees(self.body, stmt))
        for loan in held:
            for func in sorted(captured[loan.place.local] & run):
                again = run_again(shown_name(func), self.name(loan.place.local))
                raise error_in(stmt.span, Code.BORROW_CONFLICT, *again)

    def handed_over(self, stmt: Statement | Terminator, loan: Loan) -> bool:
        whole = set(loan.place.projection) <= {Deref()}
        checked = isinstance(stmt, Call) and isinstance(stmt.callee, FnDef)
        rests = loan.id in self.resting.values()
        return whole and ((loan.two_phase and not rests) or (checked and self.after[id(stmt)].isdisjoint(loan.keepers)))

    def check_assign(self, stmt: Assign, uninit: Unset, loans: list[Loan]) -> None:
        rv = stmt.rvalue
        self.receiver = None if stmt.place.projection else stmt.place.local
        for op in rvalue_operands(rv):
            if stmt.place.local in self.returning and isinstance(op, Move) and passes_on(rv):
                self.want_lending(op.place)
            self.operand(op, uninit, loans, stmt.span)
        self.receiver = None
        if isinstance(rv, Ref | Lookup):
            mutable = Access.RESERVE if rv.call is not None else Access.MUT
            kind = Access.SHARED if rv.kind is RefKind.SHARED else mutable
            self.require_init(rv.place, uninit, stmt.span)
            self.access(rv.place, kind, loans, stmt.span, rv.call)
        elif isinstance(rv, Len | ClassTest):
            self.use(rv.place, Access.READ, uninit, loans, stmt.span)
        self.write(stmt.place, uninit, loans, stmt.span)

    def use(self, place: Place, kind: Access, uninit: Unset, loans: list[Loan], span: Span) -> None:
        self.require_init(place, uninit, span)
        self.access(place, kind, loans, span)

    def write(self, place: Place, uninit: Unset, loans: list[Loan], span: Span) -> None:
        if place.projection:
            self.require_init(place, uninit, span, True)
        self.access(place, Access.WRITE, loans, span)

    def check_view(self, term: Call | Await) -> None:
        lender = self.lender_of(term)
        dest = term.destination
        if lender is None or dest is None or not self.effects.prog.funcs[lender].viewing:
            return
        if dest.projection or not self.body.locals[dest.local].shallow:
            raise error_in(
                term.span,
                Code.MOVE_OUT_OF_BORROW,
                f"`{lender}` returns items it borrows, so its result is only read here or kept in a variable",
                fix=help_only("assign the result to a variable first, or collect `copy.deepcopy` of each item"),
            )

    def check_call(self, term: Call | Await, uninit: Unset, loans: list[Loan]) -> None:
        self.check_view(term)
        if self.lending(term) is not None and term.destination is not None:
            if self.body.locals[term.destination.local].ref is RefKind.MUT:
                self.want_changeable(term, term.span)
        for op in term.args:
            self.operand(op, uninit, loans, term.span)
        for op in term.args:
            if isinstance(op, Copy) and is_reference(self.body, op.place):
                self.store_through(op.place.project(Deref()), Access.ACTIVATE, loans, term.span, term.id)
        if term.destination is not None:
            self.write(term.destination, uninit, loans, term.span)

    def operand(self, op: Operand, uninit: Unset, loans: list[Loan], span: Span) -> None:
        if isinstance(op, Copy):
            self.use(op.place, Access.READ, uninit, loans, span)
        elif isinstance(op, Move):
            self.check_move(op, span)
            self.use(op.place, Access.MOVE, uninit, loans, span)

    def require_init(self, place: Place, uninit: Unset, span: Span, written: bool = False) -> None:
        reason = uninit.reason(place.local)
        if reason is not None:
            self.want_borrows(place.local)
            notes = tuple(
                Note(n.span, f"{n.message}, in the previous iteration") if n.span == span else n for n in reason.notes
            )
            name = self.name(place.local)
            text = f"`{name}` {reason.text}"
            if reason is UNASSIGNED and name.startswith(FIELD_LOCAL):
                text = f"field `{name}` is not assigned on every path of `__init__`"
            raise error_in(span, reason.code, text, notes, reason.fix)
        for part, why in uninit.parts.items():
            if (nested(part, place) and not (written and part == place)) or (nested(place, part) and not written):
                text = place_text(self.body, part, self.fields)
                said = f"`{text}` {why.text}"
                if part != place and nested(place, part):
                    said = f"`{place_text(self.body, place, self.fields)}` is used after `{text}` was moved out of it"
                raise error_in(span, why.code, said, why.notes, why.fix)

    def copy_hint(self, op: Move) -> Fix | None:
        place = op.place
        hint = copy_call(place_type(self.body, place, self.fields), place_text(self.body, place, self.fields))
        return copy_fix(hint, op.span, "copy it")

    def check_move(self, op: Move, span: Span) -> None:
        place, where = op.place, op.span or span
        root = self.body.locals[place.local]
        if root.kind is Kind.GLOBAL:
            fix = self.copy_hint(op) or readonly_fix(root.text)
            raise error_in(where, Code.READONLY_GLOBAL, readonly_value(root.text, "moved out"), fix=fix)
        into = None if self.receiver is None else self.body.locals[self.receiver]
        into_view = into is not None and into.borrowing
        if root.kind is Kind.VIEW and root.name and not place.projection and not into_view:
            raise error_in(
                where,
                Code.MOVE_OUT_OF_BORROW,
                f"cannot move out of `{root.text}`; {BORROWED_ITEMS}",
                fix=help_only("keep it in this function, or collect `copy.deepcopy` of each item"),
            )
        if root.borrowing and root.kind is not Kind.RETURN and not (into is not None and into.shallow):
            if holds_views(place_type(self.body, place, self.fields)):
                raise error_in(
                    where,
                    Code.MOVE_OUT_OF_BORROW,
                    f"cannot move out of `{root.text}`; {BORROWED_ITEMS}",
                    fix=help_only("unpack the items into variables, or collect `copy.deepcopy` of each item"),
                )
        if movable(self.body, place) or moves_part(self.body, place, self.fields):
            return
        inside = any(isinstance(p, Field | Index | Downcast) for p in place.projection)
        if root.kind in (Kind.READ, Kind.INOUT) and (not inside or narrowed_whole(self.body, place)):
            self.want(root, Mode.OWN)
        if inside and not narrowed_whole(self.body, place):
            fix = self.copy_hint(op)
            raise error_in(where, Code.MOVE_OUT_OF_BORROW, "cannot move out of a field or a list element", fix=fix)
        decl = self.body.locals[place.local]
        name = self.name(place.local)
        if decl.kind is Kind.BORROW:
            self.wanted.owning.add((self.body.name, decl.name or ""))
            raise error_in(
                where, Code.MOVE_OUT_OF_BORROW, f"cannot move out of `{name}`; it borrows a field or a list element"
            )
        fix = copy_fix(copy_call(place_type(self.body, place, self.fields), name), op.span, "copy it")
        raise error_in(where, Code.MOVE_OUT_OF_BORROW, f"cannot move out of {decl.kind.value} `{name}`", fix=fix)

    def check_mutable(self, place: Place, span: Span, rebinds: bool = False) -> None:
        if not place.projection or not isinstance(place.projection[0], Deref):
            return
        decl = self.body.locals[place.local]
        if decl.ref is not RefKind.SHARED:
            return
        name = self.name(place.local)
        if place.local in self.lent_by:
            self.want_changeable(self.lent_by[place.local], span)
        if decl.kind is Kind.GLOBAL:
            raise error_in(span, Code.READONLY_GLOBAL, readonly_value(name, "changed"), fix=readonly_fix(name))
        if decl.kind is Kind.READ:
            self.want_change(decl, rebinds)
            raise error_in(
                span, Code.READONLY_PARAMETER, f"cannot change read-only parameter `{name}`", fix=inout_fix(decl)
            )
        if decl.kind is Kind.CAPTURE:
            self.want(decl, Mode.INOUT)
            raise error_in(
                span,
                Code.READONLY_PARAMETER,
                f"a nested function reads `{name}` of the function around it and cannot change it",
                fix=help_only(f"pass `{name}` to it as an `inout[...]` parameter"),
            )
        if decl.kind is Kind.LOOP:
            raise error_in(
                span, Code.BORROWED_MUTATION, f"cannot change loop variable `{name}`; it borrows a list element"
            )
        thrown = isinstance(decl.ty, ClassT) and self.effects.prog.classes[decl.ty.name].thrown
        lender = "an exception that others may hold too" if thrown else "a field or a list element"
        raise error_in(span, Code.BORROWED_MUTATION, f"cannot change `{name}`; it borrows {lender}")

    def check_borrowed_items(self, place: Place, kind: Access, span: Span) -> None:
        decl = self.body.locals[place.local]
        if decl.kind is Kind.VIEW and (kind is not Access.WRITE or place.projection):
            raise error_in(
                span,
                Code.BORROWED_MUTATION,
                f"cannot change `{decl.text}`; {BORROWED_ITEMS}",
                fix=help_only("collect `copy.deepcopy` of each item into a list of its own"),
            )

    def want_change(self, decl: LocalDecl, rebinds: bool) -> None:
        if not rebinds:
            self.want(decl, Mode.INOUT)
        elif immutable(decl.ty):
            self.want(decl, Mode.OWN)

    def want_changeable(self, call: Call | Await, span: Span) -> None:
        func = self.lender_of(call)
        assert func is not None
        lends = self.effects.prog.funcs[func].lends
        if lends is RefMode.FIXED:
            raise error_in(
                span,
                Code.BORROWED_MUTATION,
                f"the value `{func}` returns is read-only here, because `{func}` still reads what holds it",
                fix=help_only(f"return its key or index from `{func}`, and change the value where it is stored"),
            )
        if lends is RefMode.READ:
            self.wanted.changing[self.body.name, self.site_of(call)] = func

    def want_lending(self, place: Place) -> None:
        root = self.body.locals[place.local]
        stored = root.kind in (Kind.GLOBAL, Kind.BORROW, Kind.LOOP)
        inside = root.kind in (Kind.READ, Kind.INOUT) and len(place.projection) > 1
        if stored or (inside and not narrowed_whole(self.body, place)):
            self.wanted.lending.add(self.body.name)

    def want(self, decl: LocalDecl, mode: Mode) -> None:
        self.wanted.modes[self.body.name, decl.text] = mode

    def only_read(self, loan: Loan) -> bool:
        keepers = [self.body.locals[k] for k in loan.keepers or (loan.holder,)]
        return loan.kind is RefKind.SHARED or all(
            k.ref is RefKind.SHARED and not holds_loans(k.ty) and not isinstance(k.ty, FnT) for k in keepers
        )

    def access(
        self,
        place: Place,
        kind: Access,
        loans: list[Loan],
        span: Span,
        call: int | None = None,
    ) -> None:
        if kind in CHANGES:
            self.check_mutable(place, span, kind is Access.WRITE and len(place.projection) == 1)
            if call not in self.reordering or place.projection:
                self.check_borrowed_items(place, kind, span)
        self.require_free(place, kind, loans, span, call)
        if kind in STORES and place.projection[:1] == (Deref(),):
            self.store_through(place, kind, loans, span, call)

    def store_through(self, place: Place, kind: Access, loans: list[Loan], span: Span, call: int | None) -> None:
        given = self.body.locals[place.local]
        if given.ref is not RefKind.MUT:
            return
        others = [loan for loan in loans if place.local not in loan.keepers]
        for loan in loans:
            if loan.kind is RefKind.MUT and place.local in loan.keepers:
                origin = self.loans[loan.id].holder
                held = origin == place.local and loan.two_phase and given.name is None
                steps = place.projection[1:] if held else ()
                stored = Place(loan.place.local, (*loan.place.projection, *steps))
                augmented = self.body.locals[origin].kind is Kind.UPDATE
                against = self.beside_loops(stored, others) if augmented else others
                self.require_free(stored, kind, against, span, call)

    def beside_loops(self, stored: Place, loans: list[Loan]) -> list[Loan]:
        found = []
        for loan in loans:
            loop = self.loans[loan.id].holder
            rest = [keeper for keeper in loan.keepers if keeper != loop]
            if loan.kind is RefKind.MUT or not self.looping(loan) or not inside_item(stored, loan.place):
                found.append(loan)
            elif rest:
                found.append(replace(loan, holder=self.blamed(loan, rest)))
        return found

    def looping(self, loan: Loan) -> bool:
        loop = self.loans[loan.id].holder
        return self.body.locals[loop].kind is Kind.ITER and loop in loan.keepers

    def loop_item(self, loan: Loan) -> bool:
        return self.body.locals[loan.holder].kind is Kind.LOOP and self.looping(loan)

    def require_free(self, place: Place, kind: Access, loans: list[Loan], span: Span, call: int | None) -> None:
        blocking = [
            loan
            for loan in loans
            if overlaps(place, loan.place)
            and not (kind is Access.WRITE and through_reference(place, loan.place))
            and not (kind in READS and (loan.two_phase or self.only_read(loan)))
        ]
        if blocking:
            iterating = [loan for loan in blocking if self.body.locals[loan.holder].kind is Kind.ITER]
            if any(loan.holder == 0 for loan in blocking) and not self.viewing:
                self.wanted.refused.add(self.body.name)
            against = [*iterating, *blocking][0]
            shown = replace(against, holder=self.loans[against.id].holder) if self.loop_item(against) else against
            message, fix = conflict_text(self.body, kind, shown, call), self.key_fix(place, against, span)
            found = error_in(span, Code.BORROW_CONFLICT, message, (), fix)
            if not self.copied_instead(blocking):
                raise found
            self.postponed.append(found)

    def key_fix(self, place: Place, loan: Loan, span: Span) -> Fix | None:
        apart = isinstance(place_type(self.body, place, self.fields), ClassT)
        return holder_fix(self.body, self.effects.prog.funcs[self.body.name].node, loan, span, apart)

    def copied_instead(self, blocking: list[Loan]) -> bool:
        held = [(self.body.locals[loan.holder], self.loop_item(loan)) for loan in blocking]
        copied = [d.name for d, looped in held if (looped or d.kind is Kind.BORROW) and immutable(d.ty)]
        self.wanted.owning |= {(self.body.name, name) for name in copied if name}
        return len(copied) == len(blocking)


def check_body(checker: BorrowChecker) -> None:
    checker.run()
    VariantChecker(checker.body, checker.effects, checker.shared).run()
    checker.finished = True


def problems(body: Body, fields: Fields, effects: Effects) -> list[Diagnostic]:
    errors = Diagnostics()
    with errors.within():
        check_body(BorrowChecker(body, fields, effects))
    return errors.found


def check_borrows(
    bodies: list[Body], prog: Program, errors: Diagnostics, awaited: Collection[tuple[str, str]] = ()
) -> Wanted:
    fields, notes, effects = prog.fields(), prog.notes(), Effects(prog, bodies, awaited)
    wanted = Wanted(handed=handed_params(bodies, prog))
    for body in bodies:
        checker = BorrowChecker(body, fields, effects)
        ending = stoppers_named(body, prog.silent, lambda cut: problems(cut, fields, effects))
        with errors.within(None, notes.get(body.name)), ending:
            check_body(checker)
        if not checker.finished:
            wanted.broken.add(body.name)
        if not checker.finished and prog.funcs[body.name].lends is not RefMode.NEVER:
            wanted.failed.add(body.name)
        wanted.add(checker.wanted)
    return wanted
