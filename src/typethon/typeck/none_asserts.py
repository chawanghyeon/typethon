import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, span_of
from typethon.middle.types import OptT, Type, member_help
from typethon.syntax.unconditional import asserted_before
from typethon.typeck.state import FnCtxt


def held_help(cx: FnCtxt, e: ast.expr, t: Type) -> Fix | None:
    found = asserted_before(cx.errors.text_at(e), e) if isinstance(t, OptT) else None
    if found is None:
        return member_help(t)
    before, text = found
    message = "check `is not None` first: the program stops here when it is None"
    line = Span(before.lineno, 0, before.lineno, 0, span_of(e).file)
    return Fix(message, Applicability.UNSAFE, (Edit(line, text),))
