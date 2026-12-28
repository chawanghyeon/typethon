from collections.abc import Callable, Container, Generator
from contextlib import contextmanager
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostic,
    Edit,
    Fit,
    Fix,
    Span,
    error_in,
    help_only,
    span_of,
)
from typethon.middle.function_names import shown_name
from typethon.middle.program import Func
from typethon.middle.types import CoroT, OptT, diverges
from typethon.mir.body import Await, BasicBlock, Body, Call, MissingReturn, Terminator, called_function

Problem = tuple[Code, str, Span]
ENDING = help_only("end every path in a `raise` or a call that never returns, or annotate the function `-> None`")


def none_at_end(func: Func) -> Fix | None:
    result = func.returned
    node = func.node
    header = node.lineno if node.returns is None else node.returns.end_lineno
    first = min(node.body, key=lambda s: s.col_offset)
    if not isinstance(result, OptT) or first.lineno == header:
        return None
    whole = replace(span_of(node), line=first.lineno, col=0)
    edit = Edit(whole, "return None", Fit.LINE_AFTER)
    return Fix("write `return None` as its last line", Applicability.SAFE, (edit,))


def open_end(func: Func, end: MissingReturn) -> CompileError:
    if not diverges(func.ret):
        message = f"`{func.name}` can reach its end without returning a value"
        return error_in(end.span, Code.INVALID_RETURN_TYPE, message, (), none_at_end(func))
    message = f"`{shown_name(func.name)}` must never return, but it can reach its end"
    return error_in(end.span, Code.INVALID_RETURN_TYPE, message, (), ENDING)


def problem_of(d: Diagnostic) -> Problem:
    return d.code, d.message, d.span


def stopper(body: Body, term: Terminator) -> str | None:
    if isinstance(term, Await):
        future = body.locals[term.future.local].ty
        return future.func if isinstance(future, CoroT) else None
    return called_function(term)


def ended_at(body: Body, block: BasicBlock, names: Container[str]) -> BasicBlock:
    term = block.terminator
    name = stopper(body, term)
    if isinstance(term, Call | Await) and name is not None and name in names:
        return replace(block, terminator=replace(term, target=len(body.blocks)))
    return block


def ended(body: Body, names: Container[str]) -> Body:
    return replace(body, blocks=[*(ended_at(body, block, names) for block in body.blocks), BasicBlock()])


@contextmanager
def stoppers_named(body: Body, fixes: dict[str, Fix], problems: Callable[[Body], list[Diagnostic]]) -> Generator[None]:
    try:
        yield
    except CompileError as e:
        named = {stopper(body, block.terminator) for block in body.blocks}
        called = [name for name in fixes if name in named]
        tried = [*([name] for name in called), called] if called else []
        left = [(fixes[names[0]], set(map(problem_of, problems(ended(body, names))))) for names in tried]
        for i, d in enumerate(e.diagnostics):
            found = next((fix for fix, kept in left if problem_of(d) not in kept), d.fix)
            e.diagnostics[i] = replace(d, fix=found)
        raise
