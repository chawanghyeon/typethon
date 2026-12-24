import ast
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, help_only, replaced, span_of
from typethon.middle.types import FLOAT, INT, STR, ListT, Type, show
from typethon.syntax.astutil import source_text
from typethon.syntax.typed_before import same_reads, typed_before, wanted_name
from typethon.typeck.state import FnCtxt

WORDS: dict[Type, str] = {STR: "text", FLOAT: "number", INT: "number", ListT(STR): "texts"}


def typed_first(cx: FnCtxt, e: ast.expr, wanted: Type | None = None) -> Fix:
    read, word = source_text(e), WORDS.get(wanted or INT, "number")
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
        edits += [replace(edit, span=replace(edit.span, file=file)) for edit in (replaced(n, name) for n in reads)]
    message = f"read it as a typed variable, `{name}: {show(wanted)}`, which checks the value"
    return Fix(message, Applicability.UNSAFE, tuple(edits))
