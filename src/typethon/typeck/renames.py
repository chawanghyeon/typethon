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
    line_before,
    of_file,
    replaced,
    span_of,
    top_of,
)
from typethon.diagnostics.private_names import written_tree
from typethon.middle.contracts import contract_fix
from typethon.middle.types import (
    BFILE,
    FILE,
    FLOAT,
    INT,
    Mode,
    NewT,
    OpaqueT,
    Type,
    class_name,
    copy_call,
    present,
    show,
)
from typethon.syntax.astutil import filled_parameter, source_text
from typethon.syntax.branches import removed
from typethon.syntax.expressions import is_none
from typethon.syntax.method_names import method_calls_written, part_written
from typethon.syntax.rebinding import (
    changed_or_kept,
    filled_when_none,
    read_before,
    rebound,
    restarted,
    start,
    statement_at,
)
from typethon.syntax.scope_renames import (
    Renaming,
    called_with,
    definition_renamed,
    reached_by_name,
    reads_member,
    renamed_everywhere,
)
from typethon.syntax.shown import function_at, prints_variable
from typethon.typeck.annotations import converted_fix, mismatch
from typethon.typeck.float_starts import PRINTS_FLOAT, starts_as_float
from typethon.typeck.json_evidence import declared_any
from typethon.typeck.lineage import library_type
from typethon.typeck.state import FnCtxt
from typethon.typeck.tables import annotated_as
from typethon.typeck.typed_reads import computed_into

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
    return tuple(of_file(edit, file) for edit in edits)


def started_from(cx: FnCtxt, target: ast.Name, t: Type, first_value: str | None = None) -> Fix | None:
    span, name = span_of(target), source_text(target)
    text, place = top_of(cx.errors.tops, span.file).text, (span.line, span.col)
    copied = copy_call(t, name) == f"{name}.copy()"
    if not text or (not copied and first_value is None and changed_or_kept(text, place, name)):
        return None
    copy = first_value or (f"{name}.copy()" if copied else name)
    found = restarted(text, place, name, NEW)
    if found is None:
        return None
    (new, parts), first = found
    before = of_file(line_before(first, f"{new} = {copy}"), span.file)
    said = f"{KEEPS_VALUE}; start `{new}` from {'a copy of it' if copied else 'it'}"
    return Fix(said, Applicability.SAFE, (before, *written_at(span.file, parts)))


def named_by_type(cx: FnCtxt, target: ast.Name, t: Type, otherwise: Fix = OTHER_NAME) -> Fix:
    held = present(t) or t
    word = cx.errors.show(held.label) if isinstance(held, NewT) else class_name(FILE if held == BFILE else held)
    return rename(cx, target, word.rpartition(".")[2].lower(), KEEPS_TYPE) or otherwise


def texts_beside(cx: FnCtxt, text: str) -> list[str]:
    return [top.text for top in cx.errors.tops.values() if top.text != text]


def written_without(
    source: str, at: Span, parts: list[tuple[ast.AST, str]], dropped: ast.stmt | None
) -> tuple[Edit, ...]:
    if dropped is None:
        return written_at(at.file, parts)
    return (*written_at(at.file, parts), of_file(removed(source, dropped), at.file))


def called_in_place(cx: FnCtxt, e: ast.Attribute) -> Fix | None:
    text = cx.errors.text_at(e)
    found = method_calls_written(text, (span_of(e).line, span_of(e).col)) if text else None
    if found is None:
        return None
    called, parts, dropped = found
    edits = written_without(text, span_of(e), parts, dropped)
    return Fix(f"write `{called}(...)` at each call", Applicability.UNSAFE, edits)


def in_its_place(cx: FnCtxt, target: ast.Name) -> Fix | None:
    text, at = cx.errors.text_at(target), span_of(target)
    found = part_written(text, (at.line, at.col)) if text else None
    if found is None:
        return None
    path, parts, dropped = found
    edits = written_without(text, at, parts, dropped)
    return Fix(f"write `{path}` in place of `{target.id}`", Applicability.UNSAFE, edits)


def new_name(found: Renaming, certain: bool, where: str, file: int | None) -> Fix:
    trust, said = (Applicability.SAFE, "") if certain else (Applicability.UNSAFE, f", also {where}")
    return Fix(f"name it `{found.new}`{said}", trust, written_at(file, found.parts))


def free_of_taken(cx: FnCtxt, node: ast.AST, name: str) -> Fix | None:
    span, text = span_of(node), cx.errors.text_at(node)
    found = renamed_everywhere(text, (span.line, span.col), name) if text else None
    if found is None:
        return None
    others = texts_beside(cx, text) if found.parameter else []
    if any(called_with(other, found.called, name) for other in others):
        return None
    apart = found.parameter and not cx.module.executable
    unseen = apart or any(reached_by_name(other, found.called, name) for other in others)
    return new_name(found, found.certain and not unseen, "where a call passes it by name", span.file)


def free_of_definition(cx: FnCtxt, node: ast.AST, name: str) -> Fix | None:
    text = cx.errors.text_at(node)
    found = definition_renamed(text, name) if text and name in cx.reserved else None
    if found is None or any(reads_member(other, name) for other in texts_beside(cx, text)):
        return None
    alone = found.certain and cx.module.executable and len(cx.errors.tops) == 1
    return new_name(found, alone, "where other code reads it", span_of(node).file)


def filled(cx: FnCtxt, target: ast.Name) -> Fix | None:
    span, name = span_of(target), source_text(target)
    text = top_of(cx.errors.tops, span.file).text
    func = cx.func
    param = None if func is None else next((p for p in func.params if p.name == target.id), None)
    if not text or func is None or param is None or param.default is None or not is_none(param.default):
        return None
    place = (span.line, span.col)
    if changed_or_kept(text, place, name):
        return contract_fix(cx, func.name, param, Mode.OWN)
    found = filled_when_none(text, place, name)
    if found is None:
        return None
    test, line, (new, parts) = found
    edits = written_at(span.file, [(test, line), *parts])
    return Fix(f"{KEEPS_VALUE}; name the value it gets `{new}`", Applicability.SAFE, edits)


def reassigned(cx: FnCtxt, target: ast.Name, t: Type) -> CompileError:
    message = f"cannot change read-only parameter `{source_text(target)}`"
    fix = rename(cx, target, NEW, KEEPS_VALUE) or filled(cx, target) or started_from(cx, target, t) or NEW_NAME
    return error_at(target, Code.READONLY_PARAMETER, message, fix)


def rebinding(cx: FnCtxt, target: ast.Name, given: ast.expr | None, t: Type, declared: Type) -> CompileError:
    cx.retyped.add((cx.current().name, cx.bindings.key(target)))
    value = given or target
    error = mismatch(value, t, target.id, declared)
    if error.diagnostics[0].fix is not None and given is not None and not isinstance(t, OpaqueT | NewT):
        return error
    fix = turned_float(cx, target) if (declared, t) == (INT, FLOAT) else None
    fix = named_by_type(cx, target, t, fix or declared_any(cx, target, t, declared) or OTHER_NAME)
    return error_at(value, Code.INVALID_ASSIGNMENT, error.diagnostics[0].message, fix)


def computed_apart(cx: FnCtxt, target: ast.expr) -> Fix | None:
    text, span = cx.errors.text_at(target), span_of(target)
    place = (span.line, span.col)
    s = statement_at(text, place) if text else None
    if not isinstance(s, ast.AugAssign) or not isinstance(target, ast.Name):
        return None
    name = source_text(target)
    found = rebound(text, place, name, class_name(FLOAT)) if read_before(text, place, name) else None
    if found is None:
        return None
    new, parts = found
    edits = (computed_into(text, s, new, name, span.file), *written_at(span.file, parts[1:]))
    return Fix(f"{KEEPS_TYPE}; name the new value `{new}`", Applicability.SAFE, edits)


def turned_float(cx: FnCtxt, target: ast.expr) -> Fix | None:
    func = cx.func
    if func is None or not isinstance(target, ast.Name) or target.id not in {p.name for p in func.params}:
        return computed_apart(cx, target) or starts_as_float(cx, target)
    fix = started_from(cx, target, INT, f"float({source_text(target)})")
    if fix is None:
        return None
    if prints_variable(function_at(written_tree(cx.errors.text_at(target)), start(target)), target.id):
        return help_only(f"start `float({target.id})` under a name of its own; {PRINTS_FLOAT}")
    return replace(fix, applicability=Applicability.UNSAFE)


def misdeclared(cx: FnCtxt, target: ast.Name, value: ast.expr, t: Type, declared: Type) -> CompileError:
    filled = filled_parameter(target)
    if filled is not None:
        message = f"{filled} must be {show(declared)}, got {show(t)}"
        return error_at(value, Code.INVALID_ARGUMENT_TYPE, message, converted_fix(value, t, declared))
    error = mismatch(value, t, target.id, declared)
    if error.diagnostics[0].fix is not None:
        return error
    made = annotated_as(cx, value, cx.errors.show(show(t))) if library_type(cx, t) else None
    advice = made or help_only(f"annotate `{target.id}: {show(t)}`, or give it a value of type {show(declared)}")
    return error_at(value, Code.INVALID_ASSIGNMENT, error.diagnostics[0].message, advice)


def redeclared(cx: FnCtxt, target: ast.Name, t: Type, declared: Type) -> CompileError:
    message = f"`{target.id}` was already declared as {show(declared)}"
    return error_at(target, Code.INVALID_ASSIGNMENT, message, named_by_type(cx, target, t))
