import ast
import re

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, help_only, source_lines, span_of
from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import store_name
from typethon.syntax.rebinding import is_written

CALLING = re.compile(r"[\w)\]]$")


def each_of(name: str, source: ast.expr, at: ast.AST) -> ast.comprehension:
    return ast.comprehension(store_name(name, at), source, [], 0)


def stored_pair(first: str, second: str, at: ast.AST) -> ast.Tuple:
    return placed(ast.Tuple([store_name(first, at), store_name(second, at)], ast.Store()), at)


def items_written(source: ast.expr, at: ast.AST | None = None) -> ast.expr:
    if isinstance(source, ast.GeneratorExp):
        return placed(ast.ListComp(source.elt, source.generators), at or source)
    return source


def gathered_first(e: ast.GeneratorExp, source: str, opening: str, message: str) -> Fix:
    if not is_written(source, e):
        return help_only(message)
    span, closing = span_of(e), "]" if opening == "[" else ")"
    before = source_lines(source)[span.line - 1].encode()[: span.col].decode().rstrip()
    own = CALLING.search(before) is None
    first = Span(span.line, span.col + (not own), span.line, span.col + 1, span.file)
    last = Span(span.end_line, span.end_col - 1, span.end_line, span.end_col - 1 + own, span.file)
    return Fix(message, Applicability.UNSAFE, (Edit(first, opening), Edit(last, closing)))
