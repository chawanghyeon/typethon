import ast
import re
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Edit,
    Fix,
    Span,
    error_at,
    help_only,
    span_of,
    written_after,
)
from typethon.middle.contracts import type_fix
from typethon.middle.types import FLOAT, INT, JSONV, STR, DictT, ListT, OptT, Type, present, show
from typethon.syntax.astutil import source_text, stands_for
from typethon.syntax.rebinding import end, start, statement_at
from typethon.syntax.scopes import Comprehension
from typethon.syntax.typed_before import as_written, same_reads, stands_at, typed_before, wanted_name
from typethon.syntax.walk import own_nodes
from typethon.typeck.item_evidence import item_type_shown, type_shown
from typethon.typeck.state import FnCtxt

OPERATOR_TEXTS: dict[type[ast.operator], str] = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.Div: "/",
    ast.FloorDiv: "//",
    ast.Mod: "%",
    ast.Pow: "**",
}
OPENED = re.compile(rb"(^|[\s(\[{=,:])\($")
WORDS: dict[Type, str] = {STR: "text", FLOAT: "number", INT: "number", ListT(STR): "texts"}
CONVERTERS: dict[Type, tuple[str, str]] = {
    STR: ("str", "makes text of any value, where Python raises for one that is not text"),
    INT: ("int", "also takes a text or a fraction, where Python may raise"),
    FLOAT: ("float", "makes a float of a whole number, and takes a text, where Python raises"),
}


def ordered_first(cx: FnCtxt, e: ast.expr, other: ast.expr) -> Fix:
    shown, against = item_type_shown(cx, e), type_shown(cx, other, e)
    return typed_or_converted(cx, e, shown or (FLOAT if against == INT else against))


def changed_first(cx: FnCtxt, s: ast.AugAssign) -> Fix:
    target, value = s.target, s.value
    known = type_shown(cx, value, target)
    joined = known == FLOAT or (known == STR and isinstance(s.op, ast.Add))
    wanted = item_type_shown(cx, target) or (known if joined else None)
    fix = typed_first(cx, target, wanted)
    if not fix.edits or not isinstance(target, ast.Subscript):
        return fix
    source = cx.errors.text_at(s)
    place, given = ast.get_source_segment(source, target), ast.get_source_segment(source, value)
    name = fix.edits[-1].content
    text = f"({given})" if isinstance(value, ast.BinOp | ast.BoolOp | ast.IfExp) else given
    whole = Span(target.lineno, target.col_offset, *end(value), span_of(s).file)
    changed = Edit(whole, f"{place} = {name} {OPERATOR_TEXTS[type(s.op)]} {text}")
    return replace(fix, edits=(*fix.edits[:-1], changed))


def looped_over(cx: FnCtxt, e: ast.expr) -> ast.expr | None:
    if not isinstance(e, ast.Name):
        return None
    made = [n for n in own_nodes(cx.current().node) if isinstance(n, Comprehension)]
    for source in [n.generators[0] for n in made]:
        target = source.target
        if isinstance(target, ast.Name) and cx.bindings.key(target) == cx.bindings.key(e):
            return source.iter if cx.types.get(source.iter) == JSONV else None
    return None


def bare(source: str, e: ast.expr) -> Span:
    span, lines = span_of(e), source.encode().split(b"\n")
    before, after = lines[span.line - 1][: span.col], lines[span.end_line - 1][span.end_col :]
    if not isinstance(e, ast.BoolOp) or not OPENED.search(before) or not after.startswith(b")"):
        return span
    return replace(span, col=span.col - 1, end_col=span.end_col + 1)


def whole_read(e: ast.expr, wanted: Type | None) -> ast.expr:
    made = isinstance(e, ast.IfExp) or (isinstance(e, ast.Name) and e.id.startswith("$"))
    written = stands_for(e) if made else e
    if written is not e and isinstance(written, ast.expr):
        vars(written).setdefault("file", span_of(e).file)
        e = written
    while wanted == STR and isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Slice):
        e = e.value
    return e


def typed_first(cx: FnCtxt, e: ast.expr, wanted: Type | None = None) -> Fix:
    wanted = wanted or item_type_shown(cx, e)
    items = None if wanted is None else looped_over(cx, e)
    if wanted is not None and items is not None:
        e, wanted = items, ListT(wanted)
    e = whole_read(e, wanted)
    read = source_text(e)
    word = "values" if isinstance(wanted, DictT | ListT) else WORDS.get(wanted or INT, "number")
    if wanted is None:
        name = wanted_name(e, word)
        return help_only(f"put it in a typed variable first, as `{name}: int = {read}`, which checks the value")
    source = cx.errors.text_at(e)
    found = typed_before(source, e, show(wanted), word)
    if found is None:
        name = wanted_name(e, word)
        return help_only(f"put it in a typed variable first: `{name}: {show(wanted)} = {read}`, which checks the value")
    name, lines = found
    file = span_of(e).file
    edits = [Edit(Span(line, column, line, column, file), text) for line, column, text in lines]
    if not isinstance(e, ast.Name) or e.id != name:
        reads = same_reads(source, e) if wanted == STR else [e]
        edits += [Edit(replace(bare(source, n), file=file), name) for n in reads]
    message = f"read it as a typed variable, `{name}: {show(wanted)}`, which checks the value"
    return Fix(message, Applicability.UNSAFE, tuple(edits))


def converted_here(cx: FnCtxt, e: ast.expr, wanted: Type) -> Fix | None:
    if wanted not in CONVERTERS:
        return None
    name, takes = CONVERTERS[wanted]
    source = cx.errors.text_at(e)
    read = as_written(ast.parse(source), whole_read(e, wanted))
    if not stands_at(source, read, read):
        return None
    span = replace(bare(source, read), file=span_of(e).file)
    message = f"read it as `{name}({source_text(read)})`, which {takes}"
    return Fix(message, Applicability.UNSAFE, (Edit(span, f"{name}({ast.get_source_segment(source, read)})"),))


def typed_or_converted(cx: FnCtxt, e: ast.expr, wanted: Type | None) -> Fix:
    wanted = wanted or item_type_shown(cx, e)
    fix = typed_first(cx, e, wanted)
    made = None if fix.edits or wanted is None else converted_here(cx, e, wanted)
    return made or fix


def typed_target(cx: FnCtxt, key: ast.expr, whole: Type) -> Fix | None:
    held = statement_at(cx.errors.text_at(key), start(key))
    if not isinstance(held, ast.Assign) or not isinstance(held.targets[0], ast.Name) or len(held.targets) != 1:
        return None
    part = held.value.key if isinstance(held.value, ast.DictComp) else getattr(held.value, "elt", None)
    if part is None or start(part) != start(key) or end(part) != end(key):
        return None
    edit = written_after(held.targets[0], f": {cx.errors.show(show(whole))}")
    placed = replace(edit, span=replace(edit.span, file=span_of(key).file))
    found = type_fix(cx.errors, placed, "the type, which checks each key")
    return replace(found, applicability=Applicability.UNSAFE)


def require_key(cx: FnCtxt, key: ast.expr, t: Type, what: str = "a dict key", whole: Type | None = None) -> None:
    if present(t) != JSONV:
        return
    fix = None if whole is None else typed_target(cx, key, whole)
    if fix is not None:
        raise error_at(key, Code.INVALID_KEY_TYPE, f"{what} needs a known type, got {show(t)}", fix)
    var = cx.current().vars.get(cx.bindings.key(key)) if isinstance(key, ast.Name) else None
    wanted = OptT(STR) if var is not None and isinstance(var.type, OptT) else STR
    shown = item_type_shown(cx, key)
    fix = typed_first(cx, key, shown or wanted)
    made = None if fix.edits or shown is None else converted_here(cx, key, shown)
    raise error_at(key, Code.INVALID_KEY_TYPE, f"{what} needs a known type, got {show(t)}", made or fix)
