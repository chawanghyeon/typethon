import ast
from collections.abc import Iterable
from difflib import get_close_matches

from typethon.diagnostics.errors import (
    WORD,
    Applicability,
    Diagnostics,
    Edit,
    Fix,
    Span,
    help_only,
    source_lines,
    span_of,
)

ALIKE = 0.8


def near_name(name: str, known: Iterable[str]) -> str | None:
    others = sorted({other for other in known if other.isidentifier() and other != name})
    return next(iter(get_close_matches(name, others, 1, ALIKE)), None)


def near_fix(errors: Diagnostics, node: ast.expr, name: str, known: Iterable[str]) -> Fix | None:
    new = near_name(name, known)
    return None if new is None else last_word_as(errors, node, name, new, f"did you mean `{new}`?")


def last_word_as(errors: Diagnostics, node: ast.expr, old: str, new: str, message: str) -> Fix:
    at, lines = span_of(node), source_lines(errors.text_at(node))
    begin = max(at.end_col - len(old.encode()), 0)
    line = lines[at.end_line - 1] if 0 < at.end_line <= len(lines) else ""
    if line.encode()[begin : at.end_col] != old.encode():
        return help_only(message)
    return Fix(message, Applicability.UNSAFE, (Edit(Span(at.end_line, begin, at.end_line, at.end_col, at.file), new),))


def written_names(errors: Diagnostics, node: ast.expr, known: Iterable[str]) -> list[str]:
    words = set(WORD.findall(errors.text_at(node)))
    return [name for name in known if name in words]
