import ast
import re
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
from typethon.diagnostics.private_names import as_spelled, class_at

ALIKE = 0.8
PRIVATE = re.compile(r"__(?!_)\w+(?<!__)$")
OF_ITS_CLASS = "rename `{name}`: in a class Python reads a name that starts with `__` as a name of that class alone"


def near_name(name: str, known: Iterable[str]) -> str | None:
    others = sorted({other for other in known if other.isidentifier() and other != name})
    private = PRIVATE.search(name)
    same = [other for other in others if private and other[0] == "_" and other.endswith(private.group())]
    return next(iter(same or get_close_matches(name, others, 1, ALIKE)), None)


def near_fix(errors: Diagnostics, node: ast.expr, name: str, known: Iterable[str]) -> Fix | None:
    new = near_name(name, known)
    return None if new is None else last_word_as(errors, node, name, new, f"did you mean `{new}`?")


def last_word_as(errors: Diagnostics, node: ast.expr, old: str, new: str, message: str) -> Fix:
    at, source = span_of(node), errors.text_at(node)
    old, lines = as_spelled(old, class_at(source, at.line)), source_lines(source)
    if old == new:
        return help_only(OF_ITS_CLASS.format(name=new))
    begin = max(at.end_col - len(old.encode()), 0)
    line = lines[at.end_line - 1] if 0 < at.end_line <= len(lines) else ""
    if line.encode()[begin : at.end_col] != old.encode():
        return help_only(message)
    return Fix(message, Applicability.UNSAFE, (Edit(Span(at.end_line, begin, at.end_line, at.end_col, at.file), new),))


def written_names(errors: Diagnostics, node: ast.expr, known: Iterable[str]) -> list[str]:
    words = set(WORD.findall(errors.text_at(node)))
    return [name for name in known if name in words]
