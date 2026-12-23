import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.program import INIT, Collect, NestedDef, Steps
from typethon.middle.types import STR, Mode
from typethon.syntax.astutil import assigned_target
from typethon.typeck.annotations import resolve
from typethon.typeck.assignments import assign_value
from typethon.typeck.blocks import after_loop, check_loop, narrow_stored, narrowed_block
from typethon.typeck.conditions import common, narrowing
from typethon.typeck.displays import stmt_Collect, stmt_Steps
from typethon.typeck.expressions import condition, expr
from typethon.typeck.function_values import stmt_NestedDef
from typethon.typeck.loops import stmt_For
from typethon.typeck.narrowing import kill_assigned, narrow
from typethon.typeck.never_returns import note_unended
from typethon.typeck.patterns import check_match
from typethon.typeck.raising import stmt_Raise, stmt_Try
from typethon.typeck.returns import check_yield, stmt_Return
from typethon.typeck.state import FnCtxt
from typethon.typeck.stores import stmt_Assign, stmt_AugAssign, stmt_Delete


def stmt(cx: FnCtxt, s: ast.stmt) -> None:
    handler = STATEMENTS.get(type(s))
    if handler is None:
        raise error_at(s, Code.UNSUPPORTED_SYNTAX, f"unsupported statement `{type(s).__name__}`")
    outer, cx.initializing = cx.initializing, builds_value(cx, s)
    handler(cx, s)
    cx.initializing = outer
    if isinstance(s, ast.Assign | ast.AnnAssign):
        kill_assigned(cx, [s])
        narrow_stored(cx, s)


def builds_value(cx: FnCtxt, s: ast.stmt) -> bool:
    func = cx.current()
    if func.name != INIT or not isinstance(s, ast.Assign | ast.AnnAssign):
        return False
    target = assigned_target(s)
    return isinstance(target, ast.Name) and target.id in cx.module.values and s in func.node.body


def stmt_AnnAssign(cx: FnCtxt, s: ast.AnnAssign) -> None:
    if not isinstance(s.target, ast.Name):
        raise error_at(s, Code.INVALID_ASSIGNMENT, "an annotated assignment needs a plain variable")
    if s.value is None:
        raise error_at(s, Code.INVALID_ASSIGNMENT, f"`{s.target.id}` needs a value")
    assign_value(cx, s.target, s.value, resolve(cx, s.annotation))


def stmt_Expr(cx: FnCtxt, s: ast.Expr) -> None:
    if isinstance(s.value, ast.Yield):
        check_yield(cx, s.value)
        return
    if s.value in cx.entered:
        expr(cx, s.value, None, Mode.READ)
        return
    cx.discarded.add(s.value)
    if not isinstance(s.value, ast.Call | ast.Await):
        raise error_at(s, Code.UNSUPPORTED_SYNTAX, "an expression statement must be a call")
    expr(cx, s.value, None, Mode.OWN)


def stmt_If(cx: FnCtxt, s: ast.If) -> None:
    matched = cx.matches.get(s)
    if matched is not None:
        check_match(cx, matched)
    branches(cx, s)


def branches(cx: FnCtxt, s: ast.If | ast.While) -> None:
    condition(cx, s.test)
    when_true, when_false = narrowing(cx, s.test)
    if isinstance(s, ast.While):
        exits = check_loop(cx, s.body, when_true)
        after_loop(cx, s, narrowed_block(cx, s.orelse, when_false), exits)
        return
    before = dict(cx.narrowed)
    ends = [narrowed_block(cx, s.body, when_true)]
    kept, cx.narrowed = cx.narrowed, before
    ends.append(narrowed_block(cx, s.orelse, {**when_false, **cx.otherwise.get(s, {})}))
    cx.narrowed = {k: t for k, t in cx.narrowed.items() if k in kept}
    reached = [end for end in ends if end is not None]
    if reached:
        narrow(cx, common(reached))
    note_unended(cx, s.body, ends[1])
    note_unended(cx, s.orelse, ends[0])


def stmt_Assert(cx: FnCtxt, s: ast.Assert) -> None:
    condition(cx, s.test)
    if s.msg is not None and expr(cx, s.msg, STR, Mode.READ) != STR:
        raise error_at(s.msg, Code.INVALID_ARGUMENT_TYPE, "an assert message must be a str")


def stmt_While(cx: FnCtxt, s: ast.While) -> None:
    kill_assigned(cx, s.body, lent=True)
    branches(cx, s)


def stmt_Break(cx: FnCtxt, s: ast.Break | ast.Continue) -> None:
    if not cx.loops:
        raise error_at(s, Code.INVALID_LOOP, "`break` and `continue` must be inside a loop")
    leaving = cx.exits[-1]
    (leaving.breaks if isinstance(s, ast.Break) else leaving.continues).append(dict(cx.narrowed))


def stmt_Pass(cx: FnCtxt, s: ast.Pass) -> None:
    pass


STATEMENTS: dict[type[ast.stmt], Callable[..., None]] = {
    ast.AnnAssign: stmt_AnnAssign,
    ast.Assert: stmt_Assert,
    ast.Assign: stmt_Assign,
    ast.AugAssign: stmt_AugAssign,
    ast.Break: stmt_Break,
    Collect: stmt_Collect,
    ast.Continue: stmt_Break,
    ast.Delete: stmt_Delete,
    ast.Expr: stmt_Expr,
    ast.For: stmt_For,
    ast.If: stmt_If,
    NestedDef: stmt_NestedDef,
    ast.Pass: stmt_Pass,
    ast.Raise: stmt_Raise,
    ast.Return: stmt_Return,
    Steps: stmt_Steps,
    ast.Try: stmt_Try,
    ast.While: stmt_While,
}
