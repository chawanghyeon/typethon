import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Edit, Fix, Span, error_at, help_only, span_of
from typethon.middle.function_names import INIT
from typethon.middle.program import Collect, NestedDef, Steps
from typethon.middle.types import STR, Mode, Type
from typethon.resolve.nested_definitions import KEPT
from typethon.syntax.annotation_parts import generic_name
from typethon.syntax.statements import assigned_names
from typethon.typeck.annotations import ITERATORS, pinned_iterator, resolve
from typethon.typeck.assignments import assign_value
from typethon.typeck.blocks import after_loop, check_loop, decided, narrow_stored, narrowed_block
from typethon.typeck.conditions import narrow_after
from typethon.typeck.displays import stmt_Collect, stmt_Steps
from typethon.typeck.expressions import condition, expr
from typethon.typeck.function_values import stmt_NestedDef
from typethon.typeck.loops import stmt_For
from typethon.typeck.narrowing import (
    doubt_stable,
    end_picked,
    kill_assigned,
    narrow,
    run_endings,
    stable_keys,
    untouched,
    verify_untouched,
)
from typethon.typeck.never_returns import note_unended
from typethon.typeck.patterns import check_match
from typethon.typeck.raising import stmt_Raise, stmt_Try
from typethon.typeck.returns import check_yield, stmt_Return
from typethon.typeck.state import FnCtxt
from typethon.typeck.stores import stmt_Assign, stmt_AugAssign, stmt_Delete


def stmt(cx: FnCtxt, s: ast.stmt) -> None:
    handler = STATEMENTS.get(type(s))
    if isinstance(s, ast.ClassDef):
        raise class_in_function(cx, s)
    if handler is None:
        raise error_at(s, Code.UNSUPPORTED_SYNTAX, f"unsupported statement `{type(s).__name__}`")
    outer, cx.initializing = cx.initializing, builds_value(cx, s)
    handler(cx, s)
    cx.initializing = outer
    if isinstance(s, ast.Assign | ast.AnnAssign):
        kill_assigned(cx, [s])
        narrow_stored(cx, s)


def class_in_function(cx: FnCtxt, s: ast.ClassDef) -> CompileError:
    cx.poisoned.add(s.name)
    reason = vars(s).get(KEPT, "typethon compiles each class once")
    message = f"class `{s.name}` is defined in a function, and {reason}"
    advice = help_only(f"define `{s.name}` at the top level of the file, and give its objects what they read as fields")
    return error_at(s, Code.UNSUPPORTED_SYNTAX, message, advice)


def builds_value(cx: FnCtxt, s: ast.stmt) -> bool:
    func = cx.current()
    if func.name != INIT or not isinstance(s, ast.Assign | ast.AnnAssign):
        return False
    return s in func.node.body and any(name in cx.module.values for name in assigned_names(s))


def declared_type(cx: FnCtxt, s: ast.AnnAssign) -> Type:
    written, target, end = s.annotation, span_of(s.target), span_of(s.annotation)
    beside = end.line == target.end_line and end.col > target.end_col
    name = generic_name(written)
    if not beside or name is None or name not in ITERATORS:
        return resolve(cx, written)
    edit = Edit(Span(target.end_line, target.end_col, end.end_line, end.end_col, target.file), "")
    raise pinned_iterator(written, name, Fix("leave out the annotation", Applicability.SAFE, (edit,)))


def stmt_AnnAssign(cx: FnCtxt, s: ast.AnnAssign) -> None:
    if not isinstance(s.target, ast.Name):
        raise error_at(s, Code.INVALID_ASSIGNMENT, "an annotated assignment needs a plain variable")
    if s.value is None:
        advice = f"take this line out, or write the type where `{s.target.id}` is given its value with `=`"
        raise error_at(s, Code.INVALID_ASSIGNMENT, f"`{s.target.id}` needs a value", help_only(advice))
    assign_value(cx, s.target, s.value, declared_type(cx, s))


def stmt_Expr(cx: FnCtxt, s: ast.Expr) -> None:
    if isinstance(s.value, ast.Yield):
        check_yield(cx, s.value)
        end_picked(cx, s.value)
        return
    if s.value in cx.entered:
        expr(cx, s.value, None, Mode.READ)
        return
    cx.discarded.add(s.value)
    expr(cx, s.value, None, Mode.OWN if isinstance(s.value, ast.Call | ast.Await) else Mode.READ)


def stmt_If(cx: FnCtxt, s: ast.If) -> None:
    matched = cx.matches.get(s)
    if matched is not None:
        check_match(cx, matched)
    when_true, when_false = decided(cx, s)
    before = dict(cx.narrowed)
    ends = [narrowed_block(cx, s.body, when_true)]
    kept, cx.narrowed = cx.narrowed, before
    ends.append(narrowed_block(cx, s.orelse, {**when_false, **cx.otherwise.get(s, {})}))
    cx.narrowed = {k: t for k, t in cx.narrowed.items() if k in kept}
    narrow_after(cx, ends)
    note_unended(cx, s.body, ends[1])
    note_unended(cx, s.orelse, ends[0])


def stmt_Assert(cx: FnCtxt, s: ast.Assert) -> None:
    condition(cx, s.test)
    if s.msg is not None and expr(cx, s.msg, STR, Mode.READ) != STR:
        raise error_at(s.msg, Code.INVALID_ARGUMENT_TYPE, "an assert message must be a str")


def stmt_While(cx: FnCtxt, s: ast.While) -> None:
    assumed = stable_keys(cx, [*s.body, s.test])
    picked = untouched(cx, [*s.body, s.test])
    kill_assigned(cx, s.body, lent=True)
    kill_assigned(cx, [s.test])
    narrow(cx, assumed)
    known = cx.errors.mark().found
    when_true, when_false = decided(cx, s)
    if assumed and cx.errors.mark().found > known:
        doubt_stable(cx, s.body)
    exits = check_loop(cx, s.body, when_true, assumed)
    verify_untouched(cx, [*s.body, s.test], picked)
    after_loop(cx, s, narrowed_block(cx, s.orelse, when_false), exits)


def stmt_Break(cx: FnCtxt, s: ast.Break | ast.Continue) -> None:
    if not cx.loops:
        raise error_at(s, Code.INVALID_LOOP, "`break` and `continue` must be inside a loop")
    run_endings(cx, len(cx.exits))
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
