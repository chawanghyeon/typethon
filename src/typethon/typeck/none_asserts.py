import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, replaced, span_of
from typethon.middle.types import JSONV, OptT, Type, immutable, member_help
from typethon.syntax.expressions import access_path
from typethon.syntax.unconditional import asserted_before, named_before
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_reads import typed_or_converted


def held_help(cx: FnCtxt, e: ast.expr, t: Type) -> Fix | None:
    if t == JSONV:
        return typed_or_converted(cx, e, None)
    source = cx.errors.text_at(e)
    computed = any(isinstance(p, ast.Attribute) and p in cx.rewrites for p in access_path(e))
    found = asserted_before(source, e) if isinstance(t, OptT) and not computed else None
    if found is not None:
        return asserted(e, *found)
    kept = isinstance(t, OptT) and (isinstance(e, ast.Call) or immutable(t))
    named = named_before(source, e) if kept else None
    return member_help(t) if named is None else asserted(e, named[0], named[2], replaced(e, named[1]))


def asserted(e: ast.expr, before: ast.stmt, text: str, *others: Edit) -> Fix:
    message = "check `is not None` first: the program stops here when it is None"
    line = Span(before.lineno, 0, before.lineno, 0, span_of(e).file)
    return Fix(message, Applicability.UNSAFE, (Edit(line, text), *others))
