import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Edit,
    Fix,
    Span,
    error_at,
    help_only,
    inserted,
    replaced,
    span_of,
    top_of,
)
from typethon.middle.types import Type, class_name, copy_call, present, show
from typethon.syntax.astutil import source_text
from typethon.syntax.rebinding import rebound, restarted
from typethon.typeck.annotations import mismatch
from typethon.typeck.state import FnCtxt

KEEPS_TYPE = "a variable keeps one type"
KEEPS_VALUE = "the caller's variable does not change"
NEW = "new"
OTHER_NAME = help_only(f"{KEEPS_TYPE}; give the new value a name of its own")
NEW_NAME = help_only(f"give the new value a name of its own, as {KEEPS_VALUE}")


def rename(cx: FnCtxt, target: ast.Name, word: str, why: str) -> Fix | None:
    span = span_of(target)
    text = top_of(cx.errors.tops, span.file).text
    found = rebound(text, (span.line, span.col), source_text(target), word) if text else None
    if found is None:
        return None
    new, parts = found
    edits = written_at(span.file, parts)
    return Fix(f"{why}; name the new value `{new}`", Applicability.SAFE, edits)


def written_at(file: int | None, parts: list[tuple[ast.AST, str]]) -> tuple[Edit, ...]:
    edits = [replaced(node, content) for node, content in parts]
    return tuple(replace(e, span=replace(e.span, file=file)) for e in edits)


def started_from(cx: FnCtxt, target: ast.Name, t: Type) -> Fix | None:
    span, name = span_of(target), source_text(target)
    text, copy = top_of(cx.errors.tops, span.file).text, copy_call(t, name)
    found = restarted(text, (span.line, span.col), name, NEW) if text and copy == f"{name}.copy()" else None
    if found is None:
        return None
    (new, parts), (line, col) = found
    first = replace(inserted(line, f"{new} = {copy}\n{' ' * col}", col), span=Span(line, col, line, col, span.file))
    said = f"{KEEPS_VALUE}; start `{new}` from a copy of it"
    return Fix(said, Applicability.SAFE, (first, *written_at(span.file, parts)))


def named_by_type(cx: FnCtxt, target: ast.Name, t: Type) -> Fix:
    return rename(cx, target, class_name(present(t) or t).lower(), KEEPS_TYPE) or OTHER_NAME


def reassigned(cx: FnCtxt, target: ast.Name, t: Type) -> CompileError:
    message = f"cannot change read-only parameter `{source_text(target)}`"
    fix = rename(cx, target, NEW, KEEPS_VALUE) or started_from(cx, target, t) or NEW_NAME
    return error_at(target, Code.READONLY_PARAMETER, message, fix)


def rebinding(cx: FnCtxt, target: ast.Name, value: ast.expr, t: Type, declared: Type) -> CompileError:
    error = mismatch(value, t, target.id, declared)
    fix = named_by_type(cx, target, t) if error.diagnostics[0].fix is None else None
    return error if fix is None else error_at(value, Code.INVALID_ASSIGNMENT, str(error.diagnostics[0].message), fix)


def misdeclared(target: ast.Name, value: ast.expr, t: Type, declared: Type) -> CompileError:
    error = mismatch(value, t, target.id, declared)
    if error.diagnostics[0].fix is not None:
        return error
    advice = help_only(f"annotate `{target.id}: {show(t)}`, or give it a value of type {show(declared)}")
    return error_at(value, Code.INVALID_ASSIGNMENT, error.diagnostics[0].message, advice)


def redeclared(cx: FnCtxt, target: ast.Name, t: Type, declared: Type) -> CompileError:
    message = f"`{target.id}` was already declared as {show(declared)}"
    return error_at(target, Code.INVALID_ASSIGNMENT, message, named_by_type(cx, target, t))
