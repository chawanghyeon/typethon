import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, help_only, span_of
from typethon.syntax.expressions import literal_type_name, named
from typethon.syntax.rebinding import path_to, start
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import walk
from typethon.typeck.state import FnCtxt
from typethon.validate.class_defaults import start_of
from typethon.validate.class_shape import initializer


def own_value(method: ast.FunctionDef, s: ast.stmt) -> ast.expr | None:
    value = assigned_value(s)
    local = {arg.arg for arg in method.args.args} | bound_names(method)
    return None if value is None or any(named(n, local) for n in walk(value)) else value


def set_in_init(source: str, at: tuple[int, int], name: str) -> tuple[int, str] | None:
    steps = path_to(ast.parse(source), at)
    held = next((s.stmt for s in steps if isinstance(s.stmt, ast.ClassDef)), None)
    method = next((s.stmt for s in steps if isinstance(s.stmt, ast.FunctionDef)), None)
    init = initializer(held) if held is not None else None
    if init is None or method is None or not init.args.args or not method.args.args:
        return None
    s, before = steps[-1].stmt, start_of(init)
    value = own_value(method, s)
    target = assigned_target(s) if isinstance(s, ast.Assign | ast.AnnAssign) else None
    text = None if value is None else ast.get_source_segment(source, value)
    if text is None or "\n" in text or not isinstance(target, ast.Attribute) or before.lineno == init.lineno:
        return None
    kind = literal_type_name(value)
    receiver, typed = init.args.args[0].arg, "" if kind is None else f": {kind}"
    return before.lineno, f"{' ' * before.col_offset}{receiver}.{name}{typed} = {text}\n"


def late_field(cx: FnCtxt, e: ast.Attribute) -> Fix:
    message = f"assign `self.{e.attr}` in `__init__` first"
    found = set_in_init(cx.errors.text_at(e), start(e), e.attr)
    if found is None:
        return help_only(message)
    line = Span(found[0], 0, found[0], 0, span_of(e).file)
    return Fix(message, Applicability.UNSAFE, (Edit(line, found[1]),))
