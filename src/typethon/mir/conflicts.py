import ast
from dataclasses import dataclass
from enum import Enum
from itertools import pairwise
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    NEXT_LINE,
    Applicability,
    CompileError,
    Edit,
    Fix,
    Span,
    deleted_lines,
    error_in,
    help_only,
    line_after,
    line_before,
    of_file,
    replaced,
    span_of,
    within,
)
from typethon.middle.function_names import KEY_LOCAL
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.shared_copies import apart_fix
from typethon.middle.types import (
    EXCEPTION,
    JSONV,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    FnT,
    IterT,
    Kind,
    Type,
    copy_call,
    holds_loans,
    required_type,
    show,
)
from typethon.mir.body import (
    Assign,
    Await,
    Body,
    Call,
    Deref,
    Local,
    LocalDecl,
    Place,
    Ref,
    RefKind,
    Statement,
    Terminator,
    Yield,
    node_places,
    nodes,
    span_of_node,
)
from typethon.mir.loans import Loan
from typethon.syntax.astutil import source_text, stands_for
from typethon.syntax.call_effects import QUIET_BUILTINS, QUIET_METHODS
from typethon.syntax.calls import calls_builtin
from typethon.syntax.expressions import IMPURE, access_path, changes_part, impure, named, same_expression, takes_slice
from typethon.syntax.names import loaded_names
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import Stored, assigned_name, assigned_value, is_block
from typethon.syntax.walk import walk


class Access(Enum):
    READ = "read"
    SHARED = "shared borrow"
    RESERVE = "reserved inout borrow"
    MUT = "inout borrow"
    ACTIVATE = "inout argument"
    WRITE = "write"
    MOVE = "move"


AGAIN = {
    Access.READ: Applicability.SAFE,
    Access.SHARED: Applicability.SAFE,
    Access.RESERVE: Applicability.UNSAFE,
    Access.MUT: Applicability.UNSAFE,
    Access.ACTIVATE: Applicability.UNSAFE,
}


@dataclass(frozen=True)
class Conflict:
    kind: Access
    span: Span
    movable: bool
    refills: list[Span]
    reorders: list[Span]


READS = (Access.READ, Access.SHARED, Access.RESERVE)
CHANGES = (Access.RESERVE, Access.MUT, Access.WRITE)
STORES = (Access.MUT, Access.WRITE)
NEW_NAME = help_only("give the new value a name of its own, as the caller's variable does not change")


def copy_fix(hint: str, where: Span | None, verb: str) -> Fix | None:
    needs = (("copy", ""),) if hint.startswith("copy.") else ()
    return None if where is None else Fix(f"{verb}: `{hint}`", Applicability.UNSAFE, (Edit(where, hint),), needs)


def copied_first(name: str) -> Fix:
    return help_only(f"copy what it needs of `{name}` into a local first")


def effect_conflict(name: str, stmt: Statement | Terminator, act: str) -> str:
    if isinstance(stmt, Await):
        return f"`{name}` is borrowed across this `await`, where another task can change it"
    if isinstance(stmt, Yield):
        return f"`{name}` is borrowed across this `yield`, where the caller can change it"
    return f"{act} the module-level `{name}` while it is still borrowed here"


HELD = {
    Kind.LOOP: "cannot {verb} `{root}` while `{name}` still refers to one of its items after the loop",
    Kind.UPDATE: "cannot {verb} `{root}` while `{text}` waits for the value of its augmented assignment",
    Kind.INDEXED: "cannot {verb} `{root}` while its item `{text}` waits for an index",
    Kind.BORROW: "cannot {verb} `{root}` while `{name}` borrows it",
    Kind.VIEW: "cannot {verb} `{root}` while the list `{name}` still holds items borrowed from it",
    Kind.GATHER: "cannot {verb} `{root}` while the list `{name}` gathers items borrowed from it",
}
ADVICE = {
    Kind.LOOP: "read what you need of `{name}` inside the loop",
    Kind.UPDATE: "work out the new value in a variable first",
    Kind.INDEXED: "work out the index in a variable first",
    Kind.BORROW: "finish with `{name}` first and read it again after this, or copy what you need of it into a local",
    Kind.VIEW: "finish with the list `{name}` first, or fill it with copies",
    Kind.GATHER: "finish with the list `{name}` first, or fill it with copies",
}
GROWING = frozenset({"append", "extend", "add", "setdefault"}) | QUIET_METHODS
SHIFTING = ("insert", "pop", "popitem", "remove", "clear", "sort", "reverse")
OTHER_ADVICE = "work out one of the two in a variable first"
WAITING = (Kind.INDEXED, Kind.UPDATE, Kind.TEMP)
ONE_LINE = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return)
SKIPPING = (ast.IfExp, ast.BoolOp, ast.Lambda, ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)


def made_at(body: Body, holder: Local) -> list[Span]:
    return [
        node.span
        for block in body.blocks
        for node in [*block.statements, block.terminator]
        if isinstance(node, Assign | Call | Await) and node.written == Place(holder)
    ]


def ended_with_call(body: Body, loan: Loan, name: str) -> CompileError:
    given = [node for node in nodes(body) if node.written == Place(0)]
    lending = [n for n in given if {loan.place.local, loan.holder} & {place.local for place in node_places(n)[0]}]
    text = body.locals[loan.place.local].text
    message = f"`{name}` lends a part of its own `{text}`, which ends with the call"
    fix = help_only("return a value of its own: leave out `borrow[...]`, and copy a part with `copy.deepcopy(...)`")
    return error_in(span_of_node([*lending, *given][0]), Code.BORROW_CONFLICT, message, (), fix)


def unused_names(func: ast.AST, count: int, base: str = "key") -> list[str]:
    used = {vars(n).get("id") or vars(n).get("arg") for n in walk(func)}
    names = [base, *(f"{base}{i}" for i in range(2, len(used) + count + 2))]
    return [name for name in names if name not in used][:count]


def shares_line(func: ast.AST, stmt: ast.stmt) -> bool:
    beside = [n for n in walk(func) if isinstance(n, ast.stmt) and n.lineno == stmt.lineno and n is not stmt]
    return any(not (isinstance(n, ast.Assign) and names_key(n.targets[0])) for n in beside)


def names_key(target: ast.expr) -> bool:
    return isinstance(target, ast.Name) and target.id.startswith(KEY_LOCAL)


def read_back(func: ast.AST, stored: Stored, name: str) -> Fix | None:
    stmt, keys = stored.statement, stored.keys
    if shares_line(func, stmt):
        return None
    named = {id(key): ast.Name(text, ast.Load()) for key, text in zip(keys, unused_names(func, len(keys)), strict=True)}
    first = NEXT_LINE.join(f"{named[id(key)].id} = {source_text(key)}" for key in keys)
    line = f"{name} = {source_text(settled_place(stored.target, named))}{'[-1]' if stored.appended else ''}"
    edits = [line_before(stmt, first)] if keys else []
    edits += [Edit(span_of(key), named[id(key)].id) for key in keys]
    edits.append(line_after(stmt, line))
    return Fix(f"go on with the stored one: `{line}`", Applicability.SAFE, tuple(edits))


def settled_place(target: ast.expr, named: dict[int, ast.Name]) -> ast.expr:
    if isinstance(target, ast.Attribute):
        return ast.Attribute(settled_place(target.value, named), target.attr, ast.Load())
    if isinstance(target, ast.Subscript):
        key = named.get(id(target.slice), target.slice)
        return ast.Subscript(settled_place(target.value, named), key, ast.Load())
    return target


def moved_before(func: ast.AST, stmt: ast.stmt, key: ast.expr, name: str) -> tuple[Edit, ...]:
    at = span_of(key)
    calls = [span_of(n) for n in walk(stmt) if isinstance(n, IMPURE)]
    apart = [call for call in calls if not within(call, at) and not within(at, call)]
    if shares_line(func, stmt) or apart or not isinstance(stmt, ONE_LINE):
        return ()
    return of_file(line_before(stmt, f"{name} = {source_text(key)}"), at.file), Edit(at, name)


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
    name, skipped = unused_names(func, 1)[0], any(isinstance(n, SKIPPING) for n in parts)
    edits = moved_before(func, stmt, key, name) if movable and not skipped else ()
    message = f"keep the key in a variable first: `{name} = {source_text(key)}`"
    return Fix(message, Applicability.UNSAFE if edits else Applicability.DISPLAY, edits)


def passed_copy(body: Body, loan: Loan) -> Fix | None:
    holder, made = body.locals[loan.holder], made_at(body, loan.holder)
    argument = loan.kind is RefKind.SHARED and loan.call is not None and holder.kind is Kind.TEMP
    kept = holds_loans(holder.ty) or isinstance(holder.ty, FnT | BoxFnT)
    if not argument or kept or len(made) != 1:
        return None
    return copy_fix(copy_call(holder.ty, holder.text), made[0], "pass a copy")


def kept_exception(func: ast.AST, caught: str, held: Type) -> Fix | None:
    handled = any(isinstance(n, ast.ExceptHandler) and n.name == caught for n in walk(func))
    if not handled or required_type(held) == EXCEPTION:
        return None
    named = show(required_type(held))
    return help_only(
        f"keep it as an `Exception`: annotate what holds it with `Exception` in place of `{named}`, "
        f"and test `isinstance(..., {named})` where its fields are read"
    )


def holder_fix(body: Body, func: ast.AST, loan: Loan, conflict: Conflict, copied: Fix | None) -> Fix:
    span = conflict.span
    first = key_first(body, func, loan.holder, span, conflict.movable) or copied
    first = first or owner_first(body, func, loan, span) or taken_first(func, span)
    first = first or read_again(body, func, loan, conflict) or typed_holder(body, func, loan)
    first = first or kept_exception(func, body.locals[loan.place.local].text, body.locals[loan.holder].ty)
    return first or advice(body, conflict.kind, loan)


def typed_holder(body: Body, func: ast.AST, loan: Loan) -> Fix | None:
    holder = body.locals[loan.holder]
    if holder.kind is not Kind.BORROW or holder.ty != JSONV or holder.name is None:
        return None
    given = [n for n in walk(func) if isinstance(n, ast.stmt) and assigned_name(n) == holder.name]
    stmt = given[0] if len(given) == 1 else None
    if not isinstance(stmt, ast.Assign):
        return None
    value = stmt.value
    read = isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == "get"
    other = value.args[1] if read and isinstance(value, ast.Call) and len(value.args) == 2 else None
    if not isinstance(other, ast.Constant) or not isinstance(other.value, str | bool):
        return None
    target = f"{holder.name}: {type(other.value).__name__}"
    edit = replaced(stmt.targets[0], target)
    message = f"give `{holder.name}` a type, which checks the value and copies it: `{target} = {source_text(value)}`"
    return Fix(message, Applicability.UNSAFE, (edit,))


def gives_new(e: ast.AST) -> TypeGuard[ast.expr]:
    return isinstance(e, ast.expr) and (takes_slice(e) or not isinstance(e, ast.Name | ast.Attribute | ast.Subscript))


def owner_first(body: Body, func: ast.AST, loan: Loan, span: Span) -> Fix | None:
    owner, holder = body.locals[loan.place.local], body.locals[loan.holder]
    if owner.kind is not Kind.TEMP or not (holder.kind is Kind.BORROW or isinstance(holder.ty, IterT)):
        return None
    base = f"{holder.name}_items" if isinstance(holder.ty, IterT) and holder.name else "whole"
    for stmt in (n for n in walk(func) if isinstance(n, ast.Assign) and within(span, span_of(n))):
        parts = [n for n in walk(stmt.value) if gives_new(n) and span_of(n) != span_of(stmt.value)]
        made = [n for n in parts if source_text(n) == owner.text]
        alone = len({span_of(n) for n in made}) == 1
        edits = moved_before(func, stmt, made[0], name := unused_names(func, 1, base)[0]) if alone else ()
        if edits:
            return Fix(f"give it a name on the line before: `{name} = {owner.text}`", Applicability.SAFE, edits)
    return None


def statement_blocks(func: ast.AST) -> list[list[ast.stmt]]:
    return [held for n in walk(func) for _, held in ast.iter_fields(n) if is_block(held)]


def gives_another(name: str, run: list[ast.stmt], conflict: Conflict) -> bool:
    first, *later = run
    parts = [n for n in walk(first) if isinstance(n, ast.Attribute | ast.Subscript)]
    picked = any(isinstance(n, ast.Subscript) for n in parts)
    calls = [*conflict.refills, *(conflict.reorders if picked else [])]
    if any(changes_part(n) and any(same_expression(n, p) for p in parts) for s in later for n in walk(s)):
        return True
    return any(name in bound_names(s) or any(within(call, span_of(s)) for call in calls) for s in later)


def read_again(body: Body, func: ast.AST, loan: Loan, conflict: Conflict) -> Fix | None:
    name = body.locals[loan.holder].name
    if body.locals[loan.holder].kind is not Kind.BORROW or name is None or conflict.kind not in AGAIN:
        return None
    for block in statement_blocks(func):
        at = next((i for i, s in enumerate(block) if within(conflict.span, span_of(s))), len(block))
        made = [i for i, s in enumerate(block[:at]) if isinstance(s, ast.Assign) and named(s.targets[0], (name,))]
        if made and at < len(block) and isinstance(block[at], ONE_LINE) and not shares_line(func, block[at]):
            run = block[made[-1] : at + 1]
            return None if gives_another(name, run, conflict) else read_after(name, run, AGAIN[conflict.kind])
    return None


def kept_place(e: ast.expr) -> bool:
    path = access_path(e)
    return len(path) > 1 and isinstance(path[0], ast.Name) and not impure(e) and same_expression(stands_for(e), e)


def shifts_items(node: ast.AST) -> bool:
    if isinstance(node, ast.Call):
        return isinstance(node.func, ast.Attribute) and node.func.attr in SHIFTING
    return takes_slice(node) and not isinstance(node.ctx, ast.Load)


def reorders(node: ast.AST, roots: set[str]) -> bool:
    if not isinstance(node, ast.Call):
        return takes_slice(node) and not isinstance(node.ctx, ast.Load)
    method = node.func if isinstance(node.func, ast.Attribute) else None
    quiet = named(node.func, QUIET_BUILTINS) if method is None else method.attr in GROWING
    handed = [*node.args, *(k.value for k in node.keywords), *([] if method is None else [method.value])]
    return not quiet and any(named(access_path(e)[0], roots) for e in handed)


def read_after(name: str, run: list[ast.stmt], sure: Applicability) -> Fix | None:
    first, stmt = run[0], run[-1]
    assert isinstance(first, ast.Assign)
    place = first.value
    held = [n for n in walk(stmt) if named(n, (name,))]
    if not kept_place(place) or loaded_names(place) & set().union(*map(bound_names, run)):
        return None
    roots = {n.id for n in access_path(place)[:1] if isinstance(n, ast.Name)}
    moving = any(reorders(n, roots) for s in run[1:] for n in walk(s))
    if sure is Applicability.UNSAFE and (held or moving):
        return None
    line, unused = source_text(first), all(name not in loaded_names(s) for s in run[1:-1])
    edits = [*([deleted_lines(first)] if unused else []), *(replaced(n, source_text(place)) for n in held)]
    edits.append(line_after(stmt, line))
    return Fix(f"read `{name}` after this statement: `{line}`", sure, tuple(edits))


def written_once(func: ast.AST, stmts: tuple[ast.stmt, ...]) -> bool:
    spans = [span_of(n) for n in walk(func) if isinstance(n, ast.stmt)]
    return all(spans.count(span_of(s)) == 1 for s in stmts)


def taken_first(func: ast.AST, span: Span) -> Fix | None:
    for first, then in (pair for block in statement_blocks(func) for pair in pairwise(block)):
        if not isinstance(first, ast.Assign) or not isinstance(then, ast.Assign) or not within(span, span_of(then)):
            continue
        name, place = first.targets[0], then.targets[0]
        taken = kept_place(first.value) and same_expression(first.value, place)
        if not isinstance(name, ast.Name) or not taken or impure(then.value):
            continue
        if name.id in loaded_names(then) or not written_once(func, (first, then)):
            continue
        value = source_text(then.value)
        line = f"{name.id}, {source_text(place)} = {source_text(place)}, {value}"
        message = f"take the old value out as the new one goes in: `{line}`"
        return Fix(message, Applicability.SAFE, (replaced(first, line), deleted_lines(then)))
    return None


def advice(body: Body, kind: Access, loan: Loan) -> Fix:
    holder = body.locals[loan.holder]
    if holder.kind is Kind.ITER:
        if kind in READS:
            return help_only("loop over a list of the keys or positions, and read each item where it changes")
        return help_only("gather the changes in a list and make them after the loop, or loop over a copy")
    if holds_loans(holder.ty) and not isinstance(holder.ty, ClosureT):
        return help_only(f"finish with `{holder.text}` first, or give it a copy")
    return help_only(ADVICE.get(holder.kind, OTHER_ADVICE).format(name=holder.name))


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


def lendings(body: Body) -> list[tuple[Local, Place]]:
    given = [s for block in body.blocks for s in block.statements if isinstance(s, Assign) and not s.place.projection]
    return [(s.place.local, s.rvalue.place) for s in given if isinstance(s.rvalue, Ref)]


def lent_by(body: Body, local: Local) -> str:
    lent = [body.locals[place.local] for to, place in lendings(body) if to == local and place.projection == (Deref(),)]
    names = [decl.name for decl in lent if decl.kind is Kind.READ]
    return f"`{names[0]}`, which the caller only lends" if names else "a field or a list element"


def unnamed_conflict(body: Body, loan: Loan) -> str:
    name, root = body.locals[loan.holder].name, body.locals[loan.place.local].text
    held = [body.locals[to].name for to, place in lendings(body) if place == loan.place and to != loan.holder]
    owners = [owner for owner in held if owner is not None]
    if owners:
        return f"`{name}` still borrows the value of `{owners[0]}` that ends here, as `{owners[0]}` is given a new one"
    return f"`{name}` borrows from `{root}`, which has no name and is gone after this statement"


def passed_twice(body: Body, root: str, call: int) -> str:
    calls = [block.terminator for block in body.blocks if isinstance(block.terminator, Call)]
    if any(made.id == call and made.callee is Intrinsic.SWAP for made in calls):
        return f"this swap changes two places of `{root}` that may overlap"
    return f"`{root}` is passed as inout and also passed again in this call"


def conflict_text(body: Body, kind: Access, loan: Loan, call: int | None) -> str:
    root, holder = body.locals[loan.place.local].text, body.locals[loan.holder]
    verb = "move" if kind is Access.MOVE else "use" if kind in READS else "change"
    if holder.kind is Kind.ITER:
        return loop_conflict(kind, root)
    unnamed = body.locals[loan.place.local].kind is Kind.TEMP
    if holds_loans(holder.ty) and not isinstance(holder.ty, ClosureT):
        return held_by_future(verb, root, holder, unnamed)
    if holder.kind is Kind.BORROW and unnamed:
        return unnamed_conflict(body, loan)
    if holder.kind in HELD:
        return HELD[holder.kind].format(verb=verb, root=root, name=holder.name, text=holder.text)
    if loan.call is not None and loan.call == call:
        return passed_twice(body, root, loan.call)
    return f"`{root}` is borrowed by another argument of this call"


def sorted_copies(func: ast.AST, view: str) -> Fix:
    calls = [n for n in walk(func) if isinstance(n, ast.expr) and calls_builtin(n, "sorted")]
    named_so = [assigned_value(n) for n in walk(func) if assigned_name(n) == view]
    made = named_so or [n for n in calls if source_text(n) == view]
    advice = "collect `copy.deepcopy` of each item into a list of its own"
    only = made[0] if len(made) == 1 and made[0] in calls else None
    return help_only(advice) if only is None else apart_fix(only, advice)
