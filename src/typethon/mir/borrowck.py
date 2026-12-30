import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    CompileError,
    Edit,
    Fix,
    Note,
    Span,
    error_in,
    help_only,
    readonly_fix,
    readonly_value,
    span_of,
    within,
)
from typethon.middle.contracts import CHANGED, KEEPS, contract_fix, lending_error
from typethon.middle.function_names import FIELD_LOCAL, shown_name
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import FnDef, ParamKind
from typethon.middle.special import runs_user_code, uncopied
from typethon.middle.types import (
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    Fields,
    FnT,
    IterT,
    Kind,
    Mode,
    SetT,
    copy_call,
    holds_loans,
    immutable,
)
from typethon.mir.body import (
    Assert,
    Assign,
    Await,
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
    ending_at,
    is_reference,
    movable,
    moves_part,
    narrowed_whole,
    node_operands,
    nodes,
    place_type,
    rvalue_operands,
)
from typethon.mir.chains import chain_to_effect, chain_to_function, chain_to_store
from typethon.mir.conflicts import (
    CHANGES,
    NEW_NAME,
    READS,
    STORES,
    Access,
    Conflict,
    conflict_text,
    copied_first,
    copy_fix,
    effect_conflict,
    ended_with_call,
    holder_fix,
    kept_exception,
    lent_by,
    passed_copy,
    read_back,
    shifts_items,
    sorted_copies,
)
from typethon.mir.dataflow import Liveness, reverse_postorder, solve, states_after, states_before
from typethon.mir.lending import Roots, handed_on, passes_on, results
from typethon.mir.loans import Loan, contains, inside_item, nested, overlaps, place_text, through_reference
from typethon.mir.looped_copies import disturbed, field_of, in_order, looped_copy, loops_around, place_looped_over
from typethon.mir.lost_changes import changed_in_call, items_change, lost_change, read_beside
from typethon.mir.moves import UNASSIGNED, MaybeUninit, Reason, Unset
from typethon.mir.origins import may_return_new
from typethon.mir.reaching_loans import Keeping, Kept, ReachingLoans
from typethon.mir.stoppers import open_end
from typethon.mir.summaries import (
    Effect,
    Running,
    Summaries,
    spread,
)
from typethon.syntax.astutil import is_handed_on, source_text
from typethon.syntax.expressions import changes_part
from typethon.syntax.names import is_store, loaded_names
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import walk

REORDERING = (Intrinsic.SORT, Intrinsic.SORT_BY, Intrinsic.REVERSE)
LENT_KINDS = (Kind.GLOBAL, Kind.BORROW, Kind.LOOP, Kind.READ, Kind.INOUT)
STORING = ("append", "__setitem__")
BORROWED_ITEMS = "its items belong to the lists it borrows from"
IN_BOTH = "change the item where it is stored, as `xs[i]`, since CPython shows the change in both"
ONE_END = "hand it over where it is used last, as a copy would run its `__del__` once more"


class BorrowChecker:
    def __init__(self, body: Body, fields: Fields, summaries: Summaries) -> None:
        self.body = body
        self.fields = fields
        self.summaries = summaries
        self.finished = False
        self.copied: set[Local] = set()
        self.used_after: set[Local] = set()
        self.moved_out: set[Local] = set()
        self.refused: Local | None = None
        self.outlived: Local | None = None
        self.returning = results(body)
        self.reordering = {
            block.terminator.id
            for block in body.blocks
            if isinstance(block.terminator, Call) and block.terminator.callee in REORDERING
        }
        calls = [block.terminator for block in body.blocks if isinstance(block.terminator, Call | Await)]
        self.lent_by = {call.destination.local: call for call in calls if call.destination and self.lending(call)}
        self.lent_parts = handed_on(body, self.lent_by)
        self.own_globals()
        self.shared = summaries.shared_in(body)
        self.loans: list[Loan] = []
        by_stmt: dict[int, list[Loan]] = {}
        for block in body.blocks:
            if lent := self.lent_globals(block.terminator):
                by_stmt[id(block.terminator)] = lent
            for stmt in block.statements:
                rv = borrow_of(stmt)
                if rv is not None and isinstance(stmt, Assign) and body.locals[rv.place.local].kind is not Kind.ABSENT:
                    loan = Loan(len(self.loans), rv.place, rv.kind, stmt.place.local, rv.call)
                    self.loans.append(loan)
                    by_stmt[id(stmt)] = [loan]
                elif isinstance(stmt, Keep):
                    self.loans.append(Loan(len(self.loans), stmt.place, RefKind.SHARED, stmt.holder, None))
                    by_stmt[id(stmt)] = [self.loans[-1]]
        activated: dict[int, int] = {}
        self.resting: dict[int, int] = {}
        for loan in [loan for loan in self.loans if loan.two_phase]:
            activated[loan.id] = activated[len(self.loans) + 1] = len(self.loans)
            self.resting[loan.id] = len(self.loans) + 1
            self.loans += [replace(loan, id=activated[loan.id], call=None), replace(loan, id=self.resting[loan.id])]
        self.uninit_analysis = MaybeUninit(body, fields)
        self.iterators = {i for i, d in enumerate(body.locals) if (holds_loans(d.ty) and d.ref is None) or d.shallow}
        self.views = {i for i, d in enumerate(body.locals) if d.shallow}
        self.closing = summaries.closing_locals(body, summaries.closing)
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
                summaries.roots | summaries.lending,
                self.views,
                self.taken_apart(),
                self.closing | refs,
                self.through_references(),
                self.counted_calls(),
            ),
        )
        self.reach = solve(body, self.loan_analysis)

    def taken_apart(self) -> set[tuple[int, Local]]:
        types = {view: self.body.locals[view].ty for view in self.views}
        lent = [(loan.id, types[loan.place.local]) for loan in self.loans if loan.place.local in types]
        return {(loan, view) for view, t in types.items() for loan, whole in lent if whole not in spread(t)[1:]}

    def through_references(self) -> dict[Local | None, set[int]]:
        found: dict[Local | None, set[int]] = {}
        for loan in self.loans:
            if loan.place.projection[:1] == (Deref(),):
                found.setdefault(loan.place.local, set()).add(loan.id)
        return found

    def counted_calls(self) -> set[int]:
        calls = [block.terminator for block in self.body.blocks]
        return {id(c) for c in calls if isinstance(c, Call) and c.callee is Intrinsic.CALL and self.boxed_callee(c)}

    def boxed_callee(self, node: Call) -> bool:
        callee = node.args[0]
        return isinstance(callee, Copy | Move) and isinstance(self.body.locals[callee.place.local].ty, BoxFnT)

    def lender_of(self, node: Statement | Terminator) -> str | None:
        if isinstance(node, Await):
            return self.summaries.awaited_lender(self.body, node)
        if not isinstance(node, Call) or not isinstance(node.callee, FnDef) or node.destination is None:
            return None
        return None if self.summaries.prog.funcs[node.callee.name].coroutine else node.callee.name

    def lending(self, node: Statement | Terminator) -> bool:
        lender = self.lender_of(node)
        return lender is not None and self.summaries.prog.funcs[lender].lends

    def lent_to_change(self, node: Statement | Terminator) -> bool:
        place = node.written
        return self.lending(node) and place is not None and self.body.locals[place.local].ref is RefKind.MUT

    def own_globals(self) -> None:
        held = {d.text for d in self.body.locals if d.kind is Kind.GLOBAL}
        for block in self.body.blocks:
            if not self.lending(block.terminator):
                continue
            for name in sorted(self.reached(block.terminator) - held):
                held.add(name)
                self.body.locals.append(LocalDecl(self.summaries.types[name], Kind.GLOBAL, name, name, RefKind.SHARED))

    def reached(self, node: Statement | Terminator) -> set[str]:
        lender = self.lender_of(node)
        assert lender is not None
        return self.summaries.roots.get(lender, Roots()).names & self.summaries.changed

    def lent_globals(self, node: Statement | Terminator) -> list[Loan]:
        if not self.lending(node) or not isinstance(node, Call | Await) or node.destination is None:
            return []
        reached = self.reached(node)
        kind = RefKind.MUT if self.lent_to_change(node) else RefKind.SHARED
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
                    self.refused = stmt.defined if isinstance(stmt, Assign) else None
                    self.outlived = ending_at(block.statements, k) if k < len(block.statements) else None
                    raise

    def kept_by_program(self, statement: ast.stmt) -> bool:
        funcs, at = self.summaries.prog.funcs, span_of(statement)
        calls = [b.terminator for b in self.body.blocks if isinstance(b.terminator, Call)]
        called = [c.callee.name for c in calls if isinstance(c.callee, FnDef) and within(c.span, at)]
        return any(name.rpartition(".")[2] in STORING and funcs[name].node.lineno > 0 for name in called)

    def stored_fix(self, reason: Reason, name: str, span: Span) -> Fix | None:
        stored = self.summaries.prog.stored.get(reason.notes[0].span) if reason.code is Code.MOVED_VALUE else None
        if stored is None or within(span, span_of(stored.statement)) or self.kept_by_program(stored.statement):
            return None
        return read_back(self.summaries.prog.funcs[self.body.name].node, stored, name)

    def later_fix(self, reason: Reason, name: str, place: Place, span: Span) -> Fix | None:
        return self.stored_fix(reason, name, span) or self.copying(Place(place.local), reason.fix)

    def copying(self, place: Place, fix: Fix | None) -> Fix | None:
        prog = self.summaries.prog
        t = place_type(self.body, place, self.fields)
        if uncopied(prog.funcs, prog.classes, prog.class_rules, t):
            return None
        if fix is not None and runs_user_code(prog.funcs, prog.classes, t, ("__del__",)):
            return help_only(ONE_END)
        lost = None if fix is None or not fix.edits else lost_change(self.summaries, self.body, fix.edits[0].span)
        return fix if lost is None else help_only(lost)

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
            self.write(stmt.place, uninit, loans, stmt.span)
        elif isinstance(stmt, MissingReturn):
            raise open_end(self.summaries.prog.funcs[self.body.name], stmt)
        elif isinstance(stmt, Call | Await):
            self.check_call(stmt, uninit, loans)
        elif isinstance(stmt, SwitchInt | Assert | Yield):
            for op in node_operands(stmt):
                self.operand(op, uninit, loans, stmt.span)

    def check_keep(self, stmt: Keep, uninit: Unset, loans: list[Loan]) -> None:
        item, holder = self.body.locals[stmt.place.local], self.body.locals[stmt.holder]
        if item.ref is RefKind.MUT and not isinstance(holder.ty, ClosureT):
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
        effect = self.summaries.at(self.body, stmt)
        if self.lent_to_change(stmt):
            effect.writes |= self.summaries.roots[self.lender_of(stmt) or ""].lent.keys()
        for loan in loans:
            name = self.shared[loan.place.local]
            blocked = (waits and not self.outlives(stmt, loan)) or self.reaches(effect, loan, name)
            if blocked and not self.copied_instead([loan]):
                verb = "changes" if name in effect.writes else "reads"
                message = effect_conflict(name, stmt, f"{self.ending(stmt)} {verb}")
                notes = self.called_there(stmt, name, verb)
                raise error_in(stmt.span, Code.BORROW_CONFLICT, message, notes, copied_first(name))

    def called_there(self, stmt: Statement | Terminator, name: str, verb: str) -> tuple[Note, ...]:
        lent = self.summaries.roots[self.lender_of(stmt) or ""].lent if self.lent_to_change(stmt) else {}
        if name in lent:
            return (Note(lent[name], "this lends a part of it, which is changed after the call"),)
        start = self.summaries.callees(self.body, stmt)
        if isinstance(stmt, Await | Yield):
            start = [*start, *self.summaries.running_meanwhile(self.body, stmt)]
        shown = f"{verb} `{name}`"
        return chain_to_effect(
            self.summaries, start, shown, lambda e: name in (e.writes if verb == "changes" else e.reads | e.writes)
        )

    def ending(self, stmt: Statement | Terminator) -> str:
        dropped = place_type(self.body, stmt.place, self.fields) if isinstance(stmt, Drop) else None
        finalized = dropped is not None and self.summaries.finalizers(dropped)
        return "the `__del__` of an object that ends here" if finalized else "this call"

    def reaches(self, effect: Effect, loan: Loan, name: str) -> bool:
        return name in effect.writes or (loan.kind is RefKind.MUT and name in effect.reads)

    def outlives(self, stmt: Statement | Terminator, loan: Loan) -> bool:
        whole = ("", self.shared[loan.place.local]) not in self.summaries.anywhere.stores
        return (
            isinstance(stmt, Await)
            and whole
            and self.summaries.steady(self.body, loan.place)
            and all(self.points_at_whole(keeper) for keeper in loan.keepers)
        )

    def points_at_whole(self, keeper: Local) -> bool:
        decl = self.body.locals[keeper]
        refilled = decl.kind is Kind.ITER and type(decl.ty) is SetT
        whole = keeper in self.shared and keeper not in self.lent_parts and not refilled
        return whole or isinstance(decl.ty, CoroT)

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
        effect, replaced = self.summaries.stores_at(self.body, stmt), self.summaries.replaced(self.body, stmt)
        for loan in named:
            lent = any(other.kind is RefKind.MUT and overlaps(other.place, loan.place) for other in loans)
            reached = lent or self.shared.get(loan.place.local) in effect.writes
            stored = reached and self.summaries.refilled(self.body, loan.place, effect.stores)
            waited = isinstance(stmt, Await) and self.summaries.changed_meanwhile(self.body, loan.place)
            if stored or waited or any(contains(place, loan.place) for place in replaced):
                text, start = place_text(self.body, loan.place, self.fields), self.summaries.callees(self.body, stmt)
                start += self.summaries.running_meanwhile(self.body, stmt) if waited else []
                raise error_in(
                    stmt.span,
                    Code.BORROW_CONFLICT,
                    f"this gives `{text}` another value while this statement still uses the one it holds",
                    chain_to_store(self.summaries, start, self.summaries.slots(self.body, loan.place)),
                    fix=help_only("work out the index, key or value in a local first"),
                )

    def check_reentry(self, stmt: Statement | Terminator, loans: list[Loan]) -> None:
        captured = self.summaries.captured.get(self.body.name, {})
        held = [loan for loan in loans if loan.place.local in captured and not self.handed_over(stmt, loan)]
        if not held or not isinstance(stmt, Call | Drop):
            return
        start = self.summaries.callees(self.body, stmt)
        again = self.summaries.entered_again(self.body, stmt)
        for loan in held:
            run = {func for func, _ in again.get(loan.place.local, ())}
            for func in [] if self.copied_instead([loan]) else sorted(run):
                name = self.name(loan.place.local)
                rerun = f"this can run `{shown_name(func)}` again"
                message = f"{rerun}, which changes `{name}` while it is still borrowed here"
                notes = chain_to_function(self.summaries, start, func)
                raise error_in(stmt.span, Code.BORROW_CONFLICT, message, notes, copied_first(name))

    def handed_over(self, stmt: Statement | Terminator, loan: Loan) -> bool:
        whole = set(loan.place.projection) <= {Deref()}
        checked = isinstance(stmt, Call) and isinstance(stmt.callee, FnDef)
        rests = loan.id in self.resting.values()
        return whole and ((loan.two_phase and not rests) or (checked and self.after[id(stmt)].isdisjoint(loan.keepers)))

    def check_assign(self, stmt: Assign, uninit: Unset, loans: list[Loan]) -> None:
        rv = stmt.rvalue
        for op in rvalue_operands(rv):
            returned = stmt.place.local in self.returning and isinstance(op, Move) and passes_on(rv)
            if not returned or not self.lent_unwritten(op, stmt.span):
                self.operand(op, uninit, loans, stmt.span)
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

    def check_call(self, term: Call | Await, uninit: Unset, loans: list[Loan]) -> None:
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
            self.used_after.add(place.local)
            notes = tuple(
                Note(n.span, f"{n.message}, in the previous iteration") if n.span == span else n for n in reason.notes
            )
            name = self.name(place.local)
            text = f"`{name}` {reason.text}"
            if reason is UNASSIGNED and name.startswith(FIELD_LOCAL):
                text = f"field `{name}` is not assigned on every path of `__init__`"
            raise error_in(span, reason.code, text, notes, self.later_fix(reason, name, place, span))
        for part, why in uninit.parts.items():
            if (nested(part, place) and not (written and part == place)) or (nested(place, part) and not written):
                text = place_text(self.body, part, self.fields)
                said = f"`{text}` {why.text}"
                if part != place and nested(place, part):
                    said = f"`{place_text(self.body, place, self.fields)}` is used after `{text}` was moved out of it"
                raise error_in(span, why.code, said, why.notes, self.copying(part, why.fix))

    def copy_hint(self, op: Move) -> Fix | None:
        if isinstance(getattr(op.written, "ctx", None), ast.Store):
            return help_only("give the names it unpacks into here names of their own")
        text = place_text(self.body, op.place, self.fields) if op.written is None else source_text(op.written)
        hint = copy_call(place_type(self.body, op.place, self.fields), text)
        return self.copying(op.place, copy_fix(hint, op.span, "copy it"))

    def check_move(self, op: Move, span: Span) -> None:
        place, where = op.place, op.span or span
        root = self.body.locals[place.local]
        if root.kind is Kind.GLOBAL:
            fix = self.copy_hint(op) or readonly_fix(root.text)
            raise error_in(where, Code.READONLY_GLOBAL, readonly_value(root.text, "moved out"), fix=fix)
        if root.kind is Kind.VIEW and root.name and not place.projection:
            if op.written is not None and is_handed_on(op.written):
                return
            kept = self.own_items(place.local) if root.text.startswith(FIELD_LOCAL) else None
            raise error_in(
                kept.edits[0].span if kept is not None and kept.edits else where,
                Code.MOVE_OUT_OF_BORROW,
                f"cannot move out of `{root.text}`; {BORROWED_ITEMS}",
                fix=kept
                or self.changed_view(place.local)
                or self.copy_hint(op)
                or help_only("keep it in this function"),
            )
        if movable(self.body, place) or moves_part(self.body, place, self.fields):
            return
        inside = any(isinstance(p, Field | Index | Downcast) for p in place.projection)
        if inside and not narrowed_whole(self.body, place):
            fix = self.copy_hint(op)
            raise error_in(where, Code.MOVE_OUT_OF_BORROW, "cannot move out of a field or a list element", fix=fix)
        decl = self.body.locals[place.local]
        name = self.name(place.local)
        caught = kept_exception(self.summaries.prog.funcs[self.body.name].node, decl.text, decl.ty)
        fix = self.owned_instead(place.local) or caught or self.copy_hint(op)
        if decl.kind is Kind.BORROW:
            self.moved_out.add(place.local)
            lender = "the exception being handled" if caught else lent_by(self.body, place.local)
            message = f"cannot move out of `{name}`; it borrows {lender}"
            raise error_in(where, Code.MOVE_OUT_OF_BORROW, message, fix=fix)
        if decl.kind is Kind.READ:
            kept = (self.copy_hint(op) if self.packed(place.local) else None) or self.contract(place.local, Mode.OWN)
            raise error_in(where, Code.READONLY_PARAMETER, KEEPS.format(name=name), fix=kept)
        lent = decl.kind is Kind.TEMP and decl.ref is not None
        message = f"`{name}` lends a stored value" if lent else f"cannot move out of {decl.kind.value} `{name}`"
        raise error_in(where, Code.MOVE_OUT_OF_BORROW, message, fix=fix)

    def check_mutable(self, place: Place, span: Span, rebinds: bool = False) -> None:
        if not place.projection or not isinstance(place.projection[0], Deref):
            return
        decl = self.body.locals[place.local]
        if decl.ref is not RefKind.SHARED:
            return
        name = self.name(place.local)
        if decl.kind is Kind.GLOBAL:
            raise error_in(span, Code.READONLY_GLOBAL, readonly_value(name, "changed"), fix=readonly_fix(name))
        if decl.kind is Kind.READ:
            fix = NEW_NAME if rebinds else self.contract(place.local, Mode.INOUT)
            raise error_in(span, Code.READONLY_PARAMETER, CHANGED.format(name=name), fix=fix)
        if decl.kind is Kind.CAPTURE:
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
        thrown = isinstance(decl.ty, ClassT) and self.summaries.prog.classes[decl.ty.name].thrown
        lender = "an exception that others may hold too" if thrown else "a field or a list element"
        raise error_in(span, Code.BORROWED_MUTATION, f"cannot change `{name}`; it borrows {lender}")

    def check_borrowed_items(self, place: Place, kind: Access, span: Span) -> None:
        decl = self.body.locals[place.local]
        if decl.kind is Kind.VIEW and (kind is not Access.WRITE or place.projection):
            fix = sorted_copies(self.summaries.prog.funcs[self.body.name].node, decl.text)
            if fix.edits and self.read_with(fix.edits, place.local, span):
                fix = help_only(IN_BOTH)
            elif not fix.edits:
                fix = self.own_items(place.local) or fix
            raise error_in(
                span,
                Code.BORROWED_MUTATION,
                f"cannot change `{decl.text}`; {BORROWED_ITEMS}",
                fix=fix,
            )

    def changed_view(self, view: Local) -> Fix | None:
        given = [s.rvalue for block in self.body.blocks for s in block.statements if isinstance(s, Assign)]
        lent = [ref for ref in given if isinstance(ref, Ref) and ref.place == Place(view)]
        return self.own_items(view) if any(ref.kind is RefKind.MUT for ref in lent) else None

    def own_items(self, view: Local) -> Fix | None:
        func, name = self.summaries.prog.funcs[self.body.name].node, self.body.locals[view].name
        made = [value for n in walk(func) if assigned_name(n) == name and (value := assigned_value(n)) is not None]
        if name is None or len(made) != 1:
            return None
        inside = [n.id for n in walk(made[0]) if is_store(n)]
        inside += [n.func.id for n in walk(made[0]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
        if items_change(self.summaries, self.body, view, loaded_names(made[0]).difference(inside)):
            return None
        return copy_fix(f"copy.deepcopy({source_text(made[0])})", span_of(made[0]), "copy it")

    def read_with(self, edits: tuple[Edit, ...], view: Local, at: Span) -> bool:
        names = [e.content.removeprefix("copy.deepcopy(").removesuffix(")") for e in edits]
        return any(read_beside(self.body, name, view, at) for name in names)

    def packed(self, local: Local) -> bool:
        return self.summaries.prog.funcs[self.body.name].params[local - 1].kind is ParamKind.PACKED

    def contract(self, local: Local, mode: Mode) -> Fix:
        param = self.summaries.prog.funcs[self.body.name].params[local - 1]
        return contract_fix(self.summaries.prog, self.body.name, param, mode)

    def owned_instead(self, local: Local) -> Fix | None:
        func, decl = self.summaries.prog.funcs[self.body.name], self.body.locals[local]
        param = func.params[local - 1] if decl.kind is Kind.INOUT and local <= len(func.params) else None
        if param is None or param.captured or func.lam or (func.receiver and local == 1):
            return None
        fix = self.contract(local, Mode.OWN)
        return fix if fix.edits else None

    def lent_unwritten(self, op: Move, span: Span) -> bool:
        func, root = self.summaries.prog.funcs[self.body.name], self.body.locals[op.place.local]
        try:
            self.check_move(op, span)
        except CompileError as e:
            if not func.may_borrow or (root.kind not in LENT_KINDS and root.ref is None) or self.returns_new():
                raise
            if func.node.returns is not None:
                raise lending_error(func, self.lent_part()) from e
            if func.untyped_result:
                return True
            raise
        return False

    def returns_new(self) -> bool:
        summaries = self.summaries

        def lends(node: Statement | Terminator) -> bool:
            callee = node.callee if isinstance(node, Call) else None
            again = isinstance(callee, FnDef) and callee.name == self.body.name
            return again or summaries.rooted(node) is not None

        return may_return_new(self.body, summaries.sources, lends)

    def lent_part(self) -> str:
        found = self.summaries.lent_from(self.body)
        if found.params:
            return f"a part of `{self.body.locals[min(found.params) + 1].text}`, which its caller only lends"
        return f"a part of the module value `{min(found.lent)}`" if found.lent else "a value stored elsewhere"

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
            ended = [loan for loan in blocking if 0 in (loan.holder, *loan.keepers)]
            if ended and self.summaries.prog.funcs[self.body.name].borrows:
                raise ended_with_call(self.body, ended[0], shown_name(self.body.name))
            against = [*iterating, *blocking][0]
            shown = replace(against, holder=self.loans[against.id].holder) if self.loop_item(against) else against
            if not self.copied_instead(blocking):
                message, fix = conflict_text(self.body, kind, shown, call), self.key_fix(kind, place, against, span)
                raise error_in(span, Code.BORROW_CONFLICT, message, (), fix)

    def key_fix(self, kind: Access, place: Place, loan: Loan, span: Span) -> Fix:
        apart = isinstance(place_type(self.body, place, self.fields), ClassT)
        func = self.summaries.prog.funcs[self.body.name].node
        copied = passed_copy(self.body, loan)
        same = copied is None or not changed_in_call(self.summaries, self.body, loan)
        same = same and self.copying(Place(loan.holder), copied) is copied
        calls = [node for node in nodes(self.body) if isinstance(node, Call)]
        refills = [node.span for node in calls if self.refilled_by(node, loan.place)]
        moved = [node.span for node in calls if self.reordered_by(node)]
        looped = None if kind in READS else self.loop_fix(func, place, loan, span)
        conflict = Conflict(kind, span, apart, refills, moved)
        return looped or holder_fix(self.body, func, loan, conflict, copied if same else None)

    def loop_fix(self, func: ast.AST, place: Place, loan: Loan, span: Span) -> Fix | None:
        *steps, last = loan.place.projection or (None,)
        whole = Place(loan.place.local, tuple(steps)) if last == Field("gone") else loan.place
        field, looped = field_of(whole), place_looped_over(self.body, func, loan, span)
        if field is None or looped is None or len(place.projection) >= len(whole.projection):
            return None
        held = place_type(self.body, whole, self.fields)
        loops = loops_around(func, span)
        funcs = self.summaries.prog.funcs
        calls = [n for n in nodes(self.body) if isinstance(n, Call) and any(within(n.span, span_of(e)) for e in loops)]
        called = self.summaries.reached_calls({name for n in calls for name in self.summaries.callees(self.body, n)})
        if in_order(held, looped[1]) and disturbed(
            [*loops, *(funcs[name].node for name in called if name in funcs)], field
        ):
            return None
        return looped_copy(held, self.body.locals[loan.holder].text, *looped)

    def refilled_by(self, node: Call, place: Place) -> bool:
        return self.summaries.refilled(self.body, place, self.summaries.at(self.body, node).stores)

    def reordered_by(self, node: Call) -> bool:
        funcs = self.summaries.prog.funcs
        called = self.summaries.reached_calls(self.summaries.callees(self.body, node))
        parts = [n for name in called if name in funcs for n in walk(funcs[name].node)]
        return any(shifts_items(n) or (isinstance(n, ast.Subscript) and changes_part(n)) for n in parts)

    def copied_instead(self, blocking: list[Loan]) -> bool:
        keepers = {keeper for loan in blocking for keeper in loan.keepers}
        behind = {loan.place.local for loan in self.loans if loan.holder in keepers}
        held = {i for i in keepers | behind if self.reads_a_value(self.body.locals[i])}
        self.copied |= held
        return bool(held)

    def reads_a_value(self, decl: LocalDecl) -> bool:
        return decl.kind is Kind.BORROW and decl.name is not None and immutable(decl.ty)
