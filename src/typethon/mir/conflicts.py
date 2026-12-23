import ast
from enum import Enum

from typethon.diagnostics.errors import Applicability, Edit, Fix, Note, Span, help_only, inserted, span_of, within
from typethon.middle.types import BoxFnT, ClassT, ClosureT, CoroT, FnT, Kind, copy_call, holds_loans
from typethon.mir.body import (
    Assign,
    Await,
    Body,
    Call,
    Local,
    LocalDecl,
    Place,
    RefKind,
    Statement,
    Terminator,
    Yield,
    written,
)
from typethon.mir.loans import Loan
from typethon.syntax.astutil import IMPURE, impure, source_text
from typethon.syntax.walk import walk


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
STORES = (Access.MUT, Access.WRITE)


def copy_fix(hint: str, where: Span | None, verb: str) -> Fix | None:
    return None if where is None else Fix(f"{verb}: `{hint}`", Applicability.UNSAFE, (Edit(where, hint),))


def inout_fix(decl: LocalDecl) -> Fix:
    message = "declare it `inout[...]`, so the caller sees the change"
    if decl.annotation is None:
        return Fix(message, Applicability.DISPLAY, ())
    a = decl.annotation
    edits = (inserted(a.line, "inout[", a.col), inserted(a.end_line, "]", a.end_col))
    return Fix(message, Applicability.UNSAFE, edits)


def copied_first(name: str) -> Fix:
    return help_only(f"copy what it needs of `{name}` into a local first")


def run_again(func: str, name: str) -> tuple[str, tuple[Note, ...], Fix]:
    said = f"this can run `{func}` again, which changes `{name}` while it is still borrowed here"
    return said, (), copied_first(name)


def effect_conflict(name: str, stmt: Statement | Terminator, act: str) -> tuple[str, tuple[Note, ...], Fix]:
    copied = copied_first(name)
    if isinstance(stmt, Await):
        return f"`{name}` is borrowed across this `await`, where another task can change it", (), copied
    if isinstance(stmt, Yield):
        return f"`{name}` is borrowed across this `yield`, where the caller can change it", (), copied
    return f"{act} the module-level `{name}` while it is still borrowed here", (), copied


HELD = {
    Kind.LOOP: "cannot {verb} `{root}` while `{name}` still refers to one of its items after the loop",
    Kind.UPDATE: "cannot {verb} `{root}` while `{text}` waits for the value of its augmented assignment",
    Kind.INDEXED: "cannot {verb} `{root}` while its item `{text}` waits for an index",
    Kind.BORROW: "cannot {verb} `{root}` while `{name}` borrows it",
    Kind.VIEW: "cannot {verb} `{root}` while the list `{name}` still holds items borrowed from it",
    Kind.GATHER: "cannot {verb} `{root}` while the list `{name}` gathers items borrowed from it",
    Kind.RETURN: "cannot {verb} `{root}` while `{text}` still holds items borrowed from it",
    Kind.TEMP: "cannot {verb} `{root}` while `{text}` still holds items borrowed from it",
}
HELD_BORROWING = (Kind.RETURN, Kind.TEMP)
WAITING = (Kind.INDEXED, Kind.UPDATE, Kind.TEMP)
ONE_LINE = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return)
SKIPPING = (ast.IfExp, ast.BoolOp, ast.Lambda, ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)


def made_at(body: Body, holder: Local) -> list[Span]:
    return [
        node.span
        for block in body.blocks
        for node in [*block.statements, block.terminator]
        if isinstance(node, Assign | Call | Await) and written(node) == Place(holder)
    ]


def unused_name(func: ast.AST) -> str:
    used = {vars(n).get("id") or vars(n).get("arg") for n in walk(func)}
    names = ["key", *(f"key{i}" for i in range(2, len(used) + 3))]
    return next(name for name in names if name not in used)


def moved_before(func: ast.AST, stmt: ast.stmt, key: ast.expr, name: str) -> tuple[Edit, ...]:
    at = span_of(key)
    beside = [n for n in walk(func) if isinstance(n, ast.stmt) and n.lineno == stmt.lineno]
    calls = [span_of(n) for n in walk(stmt) if isinstance(n, IMPURE)]
    apart = [call for call in calls if not within(call, at) and not within(at, call)]
    if len(beside) > 1 or apart or not isinstance(stmt, ONE_LINE):
        return ()
    start = Span(stmt.lineno, stmt.col_offset, stmt.lineno, stmt.col_offset, at.file)
    return Edit(start, f"{name} = {source_text(key)}\n{' ' * stmt.col_offset}"), Edit(at, name)


def key_first(body: Body, func: ast.AST, holder: Local, span: Span, movable: bool) -> Fix | None:
    parts = [n for n in walk(func) if isinstance(n, ast.expr | ast.stmt) and within(span, span_of(n))]
    slices = [n.slice for n in parts if isinstance(n, ast.Subscript) and impure(n.slice)]
    keys = [key for key in slices if not isinstance(key, ast.Slice) and within(span, span_of(key))]
    around, made = [n for n in parts if isinstance(n, ast.stmt)], made_at(body, holder)
    if not keys or not around or not made or body.locals[holder].kind not in WAITING:
        return None
    key, stmt = keys[-1], around[-1]
    if any(within(at, span_of(key)) or not within(at, span_of(stmt)) for at in made):
        return None
    name, skipped = unused_name(func), any(isinstance(n, SKIPPING) for n in parts)
    edits = moved_before(func, stmt, key, name) if movable and not skipped else ()
    message = f"keep the key in a variable first: `{name} = {source_text(key)}`"
    return Fix(message, Applicability.UNSAFE if edits else Applicability.DISPLAY, edits)


def passed_copy(body: Body, loan: Loan) -> Fix | None:
    holder, made = body.locals[loan.holder], made_at(body, loan.holder)
    argument = loan.kind is RefKind.SHARED and loan.call is not None and holder.kind is Kind.TEMP
    kept = holder.borrowing or holds_loans(holder.ty) or isinstance(holder.ty, FnT | BoxFnT)
    if not argument or kept or len(made) != 1:
        return None
    return copy_fix(copy_call(holder.ty, holder.text), made[0], "pass a copy")


def holder_fix(body: Body, func: ast.AST, loan: Loan, span: Span, movable: bool) -> Fix | None:
    return key_first(body, func, loan.holder, span, movable) or passed_copy(body, loan)


def loop_conflict(kind: Access, root: str) -> str:
    if kind is Access.MOVE:
        return f"cannot move `{root}` while looping over it"
    if kind in READS:
        return f"cannot use `{root}` while a loop changes its elements"
    return f"cannot change `{root}` while looping over it"


def held_by_future(verb: str, root: str, holder: LocalDecl, temporary: bool) -> str:
    if isinstance(holder.ty, CoroT):
        return f"cannot {verb} `{root}` while the coroutine `{holder.text}` borrows it, as it may wait at an `await`"
    kind = "cursor" if isinstance(holder.ty, ClassT) else "iterator"
    if temporary:
        return f"`{root}` is dropped at the end of its statement while {kind} `{holder.text}` still borrows it"
    return f"cannot {verb} `{root}` while {kind} `{holder.text}` borrows it"


def conflict_text(body: Body, kind: Access, loan: Loan, call: int | None) -> str:
    root, holder = body.locals[loan.place.local].text, body.locals[loan.holder]
    verb = "move" if kind is Access.MOVE else "use" if kind in READS else "change"
    if holder.kind is Kind.ITER:
        return loop_conflict(kind, root)
    unnamed = body.locals[loan.place.local].kind is Kind.TEMP
    if holds_loans(holder.ty) and not isinstance(holder.ty, ClosureT):
        return held_by_future(verb, root, holder, unnamed)
    if holder.kind is Kind.BORROW and unnamed:
        return f"`{holder.name}` borrows from `{root}`, which has no name and is gone after this statement"
    if holder.kind in HELD and (holder.borrowing or holder.kind not in HELD_BORROWING):
        return HELD[holder.kind].format(verb=verb, root=root, name=holder.name, text=holder.text)
    if loan.call is not None and loan.call == call:
        return f"`{root}` is passed as inout and also passed again in this call"
    return f"`{root}` is borrowed by another argument of this call"
