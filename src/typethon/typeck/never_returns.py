import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostic,
    Edit,
    Fix,
    Span,
    error_at,
    help_only,
    inside_library,
    replaced,
    span_of,
    within,
)
from typethon.middle.modes import written_name
from typethon.middle.program import INIT, FnDef, Func, shown_name
from typethon.middle.types import NEVER, NONE, BoxFnT, ClosureT, CoroT, FnT, Type, diverges
from typethon.syntax.astutil import is_none, may_fall_off, named, own_nodes, source_text
from typethon.typeck.context import CheckContext, Narrowed

NO_RETURN_IMPORT = "from typing import NoReturn\n"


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


class NeverReturns(CheckContext):
    doubted: dict[Span, str]

    def start_never(self) -> None:
        self.never, self.unended, self.doubted = set(), {}, {}

    def require_ending(self, e: ast.expr, t: Type, expected: Type | None) -> None:
        if diverges(expected) and isinstance(t, FnT | ClosureT | BoxFnT) and not diverges(t):
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{source_text(e)}` may return, and this parameter takes a function that never returns",
                help_only("pass a function annotated `-> NoReturn`"),
            )

    def refuse_return(self, func: Func, s: ast.Return) -> None:
        if diverges(func.ret):
            raise error_at(
                s,
                Code.INVALID_RETURN_TYPE,
                f"`{shown_name(func.name)}` must never return, but it returns here",
                help_only("end this path in a `raise` or an exit, or annotate the function with the type it returns"),
            )

    def result_without_value(self, func: Func) -> Type:
        ends = not comes_back(func.node) and not may_fall_off(func.node.body, self.never)
        t = NEVER if ends and func.owner not in self.open_names else NONE
        return self.returning(func, t)

    def returning(self, func: Func, t: Type) -> Type:
        return CoroT(func.ret.func, t) if isinstance(func.ret, CoroT) else t

    def target_function(self, e: ast.expr | None) -> str | None:
        target = self.calls.get(e) if isinstance(e, ast.Call) else None
        return target.name if isinstance(target, FnDef) else None

    def called_last(self, body: list[ast.stmt]) -> str | None:
        value = body[-1].value if body and isinstance(body[-1], ast.Expr) else None
        return self.target_function(value.value if isinstance(value, ast.Await) else value)

    def note_unended(self, body: list[ast.stmt], other: Narrowed | None) -> None:
        name = self.called_last(body)
        if name is not None and other is not None:
            func = self.current().name
            self.unended.update({(func, key): name for key in other if key not in self.narrowed})

    def doubt(self, e: ast.expr, key: str) -> None:
        name = self.unended.get((self.current().name, key))
        if name is not None:
            self.doubted[span_of(e)] = name

    def advised(self, e: CompileError) -> CompileError:
        return CompileError(*map(self.with_ending_fix, e.diagnostics)) if self.doubted else e

    def with_ending_fix(self, d: Diagnostic) -> Diagnostic:
        name = next((name for span, name in self.doubted.items() if covers(d.span, span)), None)
        func = None if name is None or "None" not in d.message else self.funcs.get(name)
        if func is None:
            return d
        self.check_aside(func)
        return replace(d, fix=self.ending_fixes().get(func.name, d.fix))

    def ending_fixes(self) -> dict[str, Fix]:
        silent = {name: f for name, f in self.funcs.items() if name in self.checked and says_none(f)}
        found: dict[str, Fix] = {}
        while True:
            never = self.never | self.calls_of(found)
            more = {
                name: self.ending_fix(func)
                for name, func in silent.items()
                if name not in found and not may_fall_off(func.node.body, never) and not self.redefined(func)
            }
            if not more:
                return found
            found |= more

    def calls_of(self, found: dict[str, Fix]) -> set[ast.expr]:
        if not found:
            return set()
        calls: set[ast.expr] = {e for e, t in self.calls.items() if isinstance(t, FnDef) and t.name in found}
        return calls | {e for e in self.types if isinstance(e, ast.Await) and e.value in calls}

    def redefined(self, func: Func) -> bool:
        if func.owner is None:
            return False
        method = func.name.rpartition(".")[2]
        related = [c for c in self.classes if c in self.lineage(func.owner) or func.owner in self.lineage(c)]
        found = [self.funcs[f"{c}.{method}"] for c in related if f"{c}.{method}" in self.funcs]
        return any(span_of(f.node) != span_of(func.node) for f in found)

    def ending_fix(self, func: Func) -> Fix:
        returns = func.node.returns
        assert returns is not None
        file, line = span_of(returns).file, self.import_line
        annotated = [f.node.returns for f in self.funcs.values() if named(f.node.returns, ("NoReturn",))]
        edits = [replaced(returns, "NoReturn")]
        if all(span_of(a).file != file or inside_library(a) for a in annotated if a is not None):
            edits.append(Edit(Span(line, 0, line, 0, file), NO_RETURN_IMPORT))
        name = written_name(shown_name(func.name))
        return Fix(f"annotate `{name}` `-> NoReturn`, as no path returns from it", Applicability.SAFE, tuple(edits))
