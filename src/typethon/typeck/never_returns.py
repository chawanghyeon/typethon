import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostic,
    Fix,
    Span,
    error_at,
    help_only,
    inside_library,
    replaced,
    span_of,
    within,
)
from typethon.middle.contracts import nameable
from typethon.middle.function_names import INIT, shown_name
from typethon.middle.program import FnDef, Func
from typethon.middle.types import NEVER, NONE, BoxFnT, ClosureT, CoroT, FnT, IterT, Type, diverges, has_error, show
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import is_none
from typethon.syntax.flow import may_fall_off
from typethon.syntax.walk import own_nodes
from typethon.typeck.lineage import lineage, overrides, unresolved
from typethon.typeck.state import FnCtxt, Narrowed


def covers(outer: Span, inner: Span) -> bool:
    return outer.file == inner.file and within(inner, outer)


def comes_back(node: ast.FunctionDef) -> bool:
    return any(isinstance(n, ast.Return | ast.Yield | ast.YieldFrom) for n in own_nodes(node))


def says_none(func: Func) -> bool:
    returns, name = func.node.returns, shown_name(func.name)
    if returns is None or not is_none(returns) or inside_library(returns) or "$" in name or func.name == INIT:
        return False
    written = span_of(returns) != span_of(func.node)
    return written and not name.rpartition(".")[2].startswith("__") and not comes_back(func.node)


def written_name(func: str) -> str:
    owner, _, name = func.partition("(")[0].rpartition(".")
    return f"{owner.partition('[')[0]}.{name}" if owner else name


def require_ending(e: ast.expr, t: Type, expected: Type | None) -> None:
    if diverges(expected) and isinstance(t, FnT | ClosureT | BoxFnT) and not diverges(t):
        raise error_at(
            e,
            Code.INVALID_ARGUMENT_TYPE,
            f"`{source_text(e)}` may return, and this parameter takes a function that never returns",
            help_only("pass a function annotated `-> NoReturn`"),
        )


def refuse_return(func: Func, s: ast.Return) -> None:
    if diverges(func.ret):
        raise error_at(
            s,
            Code.INVALID_RETURN_TYPE,
            f"`{shown_name(func.name)}` must never return, but it returns here",
            help_only("end this path in a `raise` or an exit, or annotate the function with the type it returns"),
        )


def never_comes_back(cx: FnCtxt, func: Func) -> bool:
    return not comes_back(func.node) and not may_fall_off(func.node.body, cx.never)


def given_by_overrides(cx: FnCtxt, func: Func) -> list[Type | None]:
    copies = [f for f in cx.funcs.values() if span_of(f.node) == span_of(func.node)]
    below = [f for copy in copies for f in overrides(cx, copy) if span_of(f.node) != span_of(func.node)]
    others = [f for f in below if not never_comes_back(cx, f)]
    written = {span_of(f.node): f for f in reversed(others)}
    for other in written.values():
        if not unresolved(other):
            cx.enter.check_aside(cx, other)
    known = {f.name: not (unresolved(f) or f.unsettled or f.lends) for f in written.values()}
    found = {f.name: f.ret.result if isinstance(f.ret, CoroT) else f.ret for f in written.values()}
    return [t if known[name] and (t == NONE or nameable(t)) and not has_error(t) else None for name, t in found.items()]


def result_of_overrides(cx: FnCtxt, func: Func) -> Type:
    found = given_by_overrides(cx, func)
    shown = {None if t is None else show(t) for t in found}
    return NONE if len(shown) != 1 or found[0] is None else found[0]


def overrides_give(cx: FnCtxt, func: Func) -> bool:
    return never_comes_back(cx, func) and any(t is None or t != NONE for t in given_by_overrides(cx, func))


def result_without_value(cx: FnCtxt, func: Func) -> Type:
    if not never_comes_back(cx, func):
        return returning(func, NONE)
    t = result_of_overrides(cx, func)
    return returning(func, NEVER if t == NONE and func.owner not in cx.open_names else t)


def returning(func: Func, t: Type) -> Type:
    if isinstance(func.ret, IterT):
        return t if isinstance(t, IterT) and t.func == func.ret.func else replace(func.ret, result=t)
    return CoroT(func.ret.func, t) if isinstance(func.ret, CoroT) else t


def target_function(cx: FnCtxt, e: ast.expr | None) -> str | None:
    target = cx.calls.get(e) if isinstance(e, ast.Call) else None
    return target.name if isinstance(target, FnDef) else None


def called_last(cx: FnCtxt, body: list[ast.stmt]) -> str | None:
    value = body[-1].value if body and isinstance(body[-1], ast.Expr) else None
    return target_function(cx, value.value if isinstance(value, ast.Await) else value)


def note_unended(cx: FnCtxt, body: list[ast.stmt], other: Narrowed | None) -> None:
    name = called_last(cx, body)
    if name is not None and other is not None:
        func = cx.current().name
        cx.unended.update({(func, key): name for key in other if key not in cx.narrowed})


def doubt(cx: FnCtxt, e: ast.expr, key: str) -> None:
    name = cx.unended.get((cx.current().name, key))
    if name is not None:
        cx.doubted[span_of(e)] = name


def advised(cx: FnCtxt, e: CompileError) -> CompileError:
    return CompileError(*(with_ending_fix(cx, d) for d in e.diagnostics)) if cx.doubted else e


def recover(cx: FnCtxt, e: CompileError) -> None:
    if cx.strict:
        raise e
    func = cx.current()
    cx.errors.record(advised(cx, e), func.node, cx.copies.get(func.node))


def with_ending_fix(cx: FnCtxt, d: Diagnostic) -> Diagnostic:
    name = next((name for span, name in cx.doubted.items() if covers(d.span, span)), None)
    func = None if name is None or "None" not in d.message else cx.funcs.get(name)
    if func is None:
        return d
    cx.enter.check_aside(cx, func)
    return replace(d, fix=ending_fixes(cx).get(func.name, d.fix))


def ending_fixes(cx: FnCtxt) -> dict[str, Fix]:
    silent = {name: f for name, f in cx.funcs.items() if name in cx.checked and says_none(f)}
    found: dict[str, Fix] = {}
    while True:
        never = cx.never | calls_of(cx, found)
        more = {
            name: ending_fix(func)
            for name, func in silent.items()
            if name not in found and not may_fall_off(func.node.body, never) and not redefined(cx, func)
        }
        if not more:
            return found
        found |= more


def calls_of(cx: FnCtxt, found: dict[str, Fix]) -> set[ast.expr]:
    if not found:
        return set()
    calls: set[ast.expr] = {e for e, t in cx.calls.items() if isinstance(t, FnDef) and t.name in found}
    return calls | {e for e in cx.types if isinstance(e, ast.Await) and e.value in calls}


def redefined(cx: FnCtxt, func: Func) -> bool:
    if func.owner is None:
        return False
    method = func.name.rpartition(".")[2]
    related = [c for c in cx.classes if c in lineage(cx, func.owner) or func.owner in lineage(cx, c)]
    found = [cx.funcs[f"{c}.{method}"] for c in related if f"{c}.{method}" in cx.funcs]
    return any(span_of(f.node) != span_of(func.node) for f in found)


def ending_fix(func: Func) -> Fix:
    returns = func.node.returns
    assert returns is not None
    name = written_name(shown_name(func.name))
    message = f"annotate `{name}` `-> NoReturn`, as no path returns from it"
    return Fix(message, Applicability.SAFE, (replaced(returns, "NoReturn"),), (("typing", "NoReturn"),))
