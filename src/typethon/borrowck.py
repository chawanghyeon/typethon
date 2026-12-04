from dataclasses import dataclass, replace
from enum import Enum

from typethon.dataflow import solve, states_before
from typethon.errors import CompileError
from typethon.mir import (
    Assign,
    Body,
    Call,
    Copy,
    Deref,
    Drop,
    Field,
    Fields,
    Index,
    Len,
    Local,
    LocalKind,
    MissingReturn,
    Move,
    Operand,
    Place,
    Ref,
    RefKind,
    Span,
    Statement,
    Terminator,
    operand_places,
    place_type,
    project_type,
    rvalue_operands,
    terminator_operands,
)
from typethon.types import ClassT, OptT, TupleT, copy_call

Uninit = dict[Local, str] | None
TRACKED_UNINIT = (LocalKind.LOCAL, LocalKind.LOOP, LocalKind.BORROW)
LOOP_HOLDERS = (LocalKind.LOOP, LocalKind.ITER)


class Access(Enum):
    READ = "read"
    SHARED = "shared borrow"
    RESERVE = "reserved inout borrow"
    MUT = "inout borrow"
    ACTIVATE = "inout argument"
    WRITE = "write"
    MOVE = "move"


READS = (Access.READ, Access.SHARED, Access.RESERVE)
CHANGES = (Access.RESERVE, Access.MUT, Access.WRITE)


@dataclass(frozen=True)
class Loan:
    id: int
    place: Place
    kind: RefKind
    holder: Local
    call: int | None

    @property
    def two_phase(self) -> bool:
        return self.kind is RefKind.MUT and self.call is not None


def overlaps(a: Place, b: Place) -> bool:
    if a.local != b.local:
        return False
    for x, y in zip(a.projection, b.projection, strict=False):
        if isinstance(x, Index) and isinstance(y, Index):
            continue
        if x != y:
            return False
    return True


def through_reference(written: Place, loan: Place) -> bool:
    depth = len(written.projection)
    return len(loan.projection) > depth and isinstance(loan.projection[depth], Deref)


def moves_whole(body: Body, place: Place) -> bool:
    if not place.projection:
        return True
    return place.projection == (Field("val"),) and isinstance(body.locals[place.local].ty, OptT)


def place_text(body: Body, place: Place, fields: Fields) -> str:
    ty = body.locals[place.local].ty
    text = body.locals[place.local].name or "..."
    for proj in place.projection:
        if isinstance(proj, Index):
            text += f"[{body.locals[proj.local].name or '...'}]"
        elif isinstance(ty, TupleT) and isinstance(proj, Field):
            text += f"[{proj.name}]"
        elif isinstance(ty, ClassT) and isinstance(proj, Field):
            text += f".{proj.name}"
        ty = project_type(ty, proj, fields)
    return text


def whole(place: Place) -> Local | None:
    return place.local if not place.projection else None


def defined(stmt: Statement | Terminator) -> Local | None:
    if isinstance(stmt, Assign):
        return whole(stmt.place)
    if isinstance(stmt, Call) and stmt.destination is not None:
        return whole(stmt.destination)
    return None


class MaybeUninit:
    backward = False

    def __init__(self, body: Body) -> None:
        self.body = body

    def bottom(self) -> Uninit:
        return None

    def boundary(self) -> Uninit:
        return {i: "is used before it is assigned" for i, d in enumerate(self.body.locals) if d.kind in TRACKED_UNINIT}

    def join(self, a: Uninit, b: Uninit) -> Uninit:
        if a is None:
            return b
        if b is None:
            return a
        out = dict(a)
        for local, reason in b.items():
            out.setdefault(local, reason)
        return out

    def moves(self, state: dict[Local, str], ops: list[Operand], span: Span) -> None:
        for op in ops:
            if isinstance(op, Move) and moves_whole(self.body, op.place) and self.body.locals[op.place.local].name:
                decl = self.body.locals[op.place.local]
                hint = copy_call(decl.ty, decl.name or "it")
                state[op.place.local] = f"was moved at line {span[0]}; use `{hint}` to keep it"

    def statement(self, state: Uninit, stmt: Statement) -> Uninit:
        if state is None or not isinstance(stmt, Assign):
            return state
        out = dict(state)
        self.moves(out, rvalue_operands(stmt.rvalue), stmt.span)
        local = defined(stmt)
        if local is not None:
            out.pop(local, None)
        return out

    def terminator(self, state: Uninit, term: Terminator) -> Uninit:
        if state is None or not isinstance(term, Call):
            return state
        out = dict(state)
        self.moves(out, list(term.args), term.span)
        local = defined(term)
        if local is not None:
            out.pop(local, None)
        return out


def statement_uses(stmt: Statement | Terminator) -> list[Local]:
    places: list[Place] = []
    if isinstance(stmt, Assign):
        for op in rvalue_operands(stmt.rvalue):
            places += operand_places(op)
        if isinstance(stmt.rvalue, Ref | Len):
            places.append(stmt.rvalue.place)
        target = stmt.place
    elif isinstance(stmt, Drop):
        target = stmt.place
    else:
        for op in terminator_operands(stmt):
            places += operand_places(op)
        target = stmt.destination if isinstance(stmt, Call) else None
    used = [local for p in places for local in p.locals()]
    if target is not None:
        used += target.locals() if target.projection else []
    return used


class Liveness:
    backward = True

    def __init__(self, body: Body) -> None:
        self.refs = {i for i, d in enumerate(body.locals) if d.ref is not None}

    def bottom(self) -> frozenset[Local]:
        return frozenset()

    def boundary(self) -> frozenset[Local]:
        return frozenset()

    def join(self, a: frozenset[Local], b: frozenset[Local]) -> frozenset[Local]:
        return a | b

    def transfer(self, live: frozenset[Local], stmt: Statement | Terminator) -> frozenset[Local]:
        local = defined(stmt)
        if local is not None:
            live = live - {local}
        return live | (set(statement_uses(stmt)) & self.refs)

    def statement(self, state: frozenset[Local], stmt: Statement) -> frozenset[Local]:
        return self.transfer(state, stmt)

    def terminator(self, state: frozenset[Local], term: Terminator) -> frozenset[Local]:
        return self.transfer(state, term)


Kept = frozenset[tuple[int, Local]]


class ReachingLoans:
    backward = False

    def __init__(self, loans: dict[int, Loan]) -> None:
        self.loans = loans

    def bottom(self) -> Kept:
        return frozenset()

    def boundary(self) -> Kept:
        return frozenset()

    def join(self, a: Kept, b: Kept) -> Kept:
        return a | b

    def transfer(self, state: Kept, stmt: Statement | Terminator) -> Kept:
        loan = self.loans.get(id(stmt))
        inherited: set[tuple[int, Local]] = set()
        if loan is not None and loan.place.projection[:1] == (Deref(),):
            inherited = {(held, loan.holder) for held, keeper in state if keeper == loan.place.local}
        local = defined(stmt)
        if local is not None:
            state = frozenset(pair for pair in state if pair[1] != local)
        if loan is not None:
            state = state | inherited | {(loan.id, loan.holder)}
        return state

    def statement(self, state: Kept, stmt: Statement) -> Kept:
        return self.transfer(state, stmt)

    def terminator(self, state: Kept, term: Terminator) -> Kept:
        return self.transfer(state, term)


class BorrowChecker:
    def __init__(self, body: Body, fields: Fields) -> None:
        self.body = body
        self.fields = fields
        self.loans: list[Loan] = []
        by_stmt: dict[int, Loan] = {}
        for block in body.blocks:
            for stmt in block.statements:
                if isinstance(stmt, Assign) and isinstance(stmt.rvalue, Ref):
                    rv = stmt.rvalue
                    loan = Loan(len(self.loans), rv.place, rv.kind, stmt.place.local, rv.call)
                    self.loans.append(loan)
                    by_stmt[id(stmt)] = loan
        self.uninit_analysis = MaybeUninit(body)
        self.live_analysis = Liveness(body)
        self.loan_analysis = ReachingLoans(by_stmt)
        self.uninit = solve(body, self.uninit_analysis)
        self.live = solve(body, self.live_analysis)
        self.reach = solve(body, self.loan_analysis)

    def active(self, kept: Kept, live: frozenset[Local]) -> list[Loan]:
        keepers: dict[int, list[Local]] = {}
        for loan_id, keeper in sorted(kept):
            if keeper in live:
                keepers.setdefault(loan_id, []).append(keeper)
        return [replace(self.loans[i], holder=self.blamed(self.loans[i], k)) for i, k in sorted(keepers.items())]

    def blamed(self, loan: Loan, keepers: list[Local]) -> Local:
        named = [k for k in keepers if self.body.locals[k].name]
        if loan.holder in keepers or not named:
            return loan.holder
        return named[0]

    def run(self) -> None:
        for b, block in enumerate(self.body.blocks):
            if self.uninit[b] is None:
                continue
            uninit = states_before(self.body, self.uninit_analysis, self.uninit, b)
            live = states_before(self.body, self.live_analysis, self.live, b)
            reach = states_before(self.body, self.loan_analysis, self.reach, b)
            for k, stmt in enumerate([*block.statements, block.terminator]):
                state = uninit[k]
                assert state is not None
                self.check(stmt, state, self.active(reach[k], live[k]))

    def name(self, local: Local) -> str:
        return self.body.locals[local].name or "this value"

    def check(self, stmt: Statement | Terminator, uninit: dict[Local, str], loans: list[Loan]) -> None:
        if isinstance(stmt, Assign):
            self.check_assign(stmt, uninit, loans)
        elif isinstance(stmt, Drop):
            if stmt.place.projection:
                self.require_init(stmt.place, uninit, stmt.span)
            self.access(stmt.place, Access.WRITE, loans, stmt.span)
        elif isinstance(stmt, MissingReturn):
            raise CompileError(f"`{self.body.name}` can reach its end without returning a value", *stmt.span)
        elif isinstance(stmt, Call):
            self.check_call(stmt, uninit, loans)
        else:
            for op in terminator_operands(stmt):
                self.operand(op, uninit, loans, (0, 0))

    def check_assign(self, stmt: Assign, uninit: dict[Local, str], loans: list[Loan]) -> None:
        rv = stmt.rvalue
        for op in rvalue_operands(rv):
            self.operand(op, uninit, loans, stmt.span)
        if isinstance(rv, Ref):
            self.require_init(rv.place, uninit, stmt.span)
            if rv.kind is RefKind.SHARED:
                self.access(rv.place, Access.SHARED, loans, stmt.span, rv.call)
            else:
                self.access(rv.place, Access.RESERVE if rv.call else Access.MUT, loans, stmt.span, rv.call)
        elif isinstance(rv, Len):
            self.require_init(rv.place, uninit, stmt.span)
            self.access(rv.place, Access.READ, loans, stmt.span)
        if stmt.place.projection:
            self.require_init(stmt.place, uninit, stmt.span)
        self.access(stmt.place, Access.WRITE, loans, stmt.span)

    def check_call(self, term: Call, uninit: dict[Local, str], loans: list[Loan]) -> None:
        for op in term.args:
            self.operand(op, uninit, loans, term.span)
        for op in term.args:
            if not isinstance(op, Copy) or op.place.projection:
                continue
            for loan in loans:
                if loan.holder == op.place.local and loan.two_phase:
                    others = [other for other in loans if other is not loan]
                    self.access(loan.place, Access.ACTIVATE, others, term.span, term.id)
        if term.destination is not None:
            self.access(term.destination, Access.WRITE, loans, term.span)

    def operand(self, op: Operand, uninit: dict[Local, str], loans: list[Loan], span: Span) -> None:
        if isinstance(op, Copy):
            self.require_init(op.place, uninit, span)
            self.access(op.place, Access.READ, loans, span)
        elif isinstance(op, Move):
            self.require_init(op.place, uninit, span)
            self.check_move(op.place, span)
            self.access(op.place, Access.MOVE, loans, span)

    def require_init(self, place: Place, uninit: dict[Local, str], span: Span) -> None:
        reason = uninit.get(place.local)
        if reason is not None:
            raise CompileError(f"`{self.name(place.local)}` {reason}", *span)

    def check_move(self, place: Place, span: Span) -> None:
        if place.projection and moves_whole(self.body, place):
            return
        decl = self.body.locals[place.local]
        if decl.kind is LocalKind.TEMP and decl.ref is None and all(isinstance(p, Field) for p in place.projection):
            return
        if any(isinstance(p, Field | Index) for p in place.projection):
            hint = copy_call(place_type(self.body, place, self.fields), place_text(self.body, place, self.fields))
            raise CompileError(f"cannot move out of a field or a list element; copy it with `{hint}`", *span)
        if not place.projection:
            return
        decl = self.body.locals[place.local]
        name = self.name(place.local)
        if decl.kind is LocalKind.BORROW:
            raise CompileError(f"cannot move out of `{name}`; it borrows a field or a list element", *span)
        hint = copy_call(place_type(self.body, place, self.fields), name)
        raise CompileError(f"cannot move out of {decl.kind.value} `{name}`; use `{hint}`", *span)

    def check_mutable(self, place: Place, span: Span) -> None:
        if not place.projection or not isinstance(place.projection[0], Deref):
            return
        decl = self.body.locals[place.local]
        if decl.ref is not RefKind.SHARED:
            return
        name = self.name(place.local)
        if decl.kind is LocalKind.READ:
            raise CompileError(f"cannot change read-only parameter `{name}`; declare it `inout[...]`", *span)
        if decl.kind is LocalKind.LOOP:
            raise CompileError(f"cannot change loop variable `{name}`; it borrows a list element", *span)
        raise CompileError(f"cannot change `{name}`; it borrows a field or a list element", *span)

    def access(
        self,
        place: Place,
        kind: Access,
        loans: list[Loan],
        span: Span,
        call: int | None = None,
    ) -> None:
        if kind in CHANGES:
            self.check_mutable(place, span)
        for loan in loans:
            if not overlaps(place, loan.place) or (kind is Access.WRITE and through_reference(place, loan.place)):
                continue
            if kind in READS and (loan.kind is RefKind.SHARED or loan.two_phase):
                continue
            raise CompileError(self.conflict(kind, loan, call), *span)

    def conflict(self, kind: Access, loan: Loan, call: int | None) -> str:
        root = self.name(loan.place.local)
        holder = self.body.locals[loan.holder]
        if holder.kind in LOOP_HOLDERS:
            if kind is Access.MOVE:
                return f"cannot move `{root}` while looping over it"
            if kind in READS:
                return f"cannot use `{root}` while a loop changes its elements"
            return f"cannot change `{root}` while looping over it"
        if holder.kind is LocalKind.BORROW:
            verb = "move" if kind is Access.MOVE else "use" if kind in READS else "change"
            return f"cannot {verb} `{root}` while `{holder.name}` borrows it"
        if loan.call is not None and loan.call == call:
            return f"`{root}` is passed as inout and also passed again in this call"
        return f"`{root}` is borrowed by another argument of this call"


def check_borrows(bodies: list[Body], fields: Fields) -> None:
    for body in bodies:
        BorrowChecker(body, fields).run()
