import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, help_only, span_of
from typethon.syntax.annotation_parts import name_of
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_on, runs_code
from typethon.syntax.expressions import is_none, literal_type_name, named
from typethon.syntax.rebinding import path_to, start
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import walk
from typethon.typeck.state import FnCtxt
from typethon.validate.class_defaults import start_of
from typethon.validate.class_shape import initializer

EMPTY = {
    "str": '""',
    "int": "0",
    "float": "0.0",
    "bool": "False",
    "list": "[]",
    "dict": "{}",
    "set": "set()",
    "Optional": "None",
}


def own_value(source: str, method: ast.FunctionDef, s: ast.stmt) -> str | None:
    value = assigned_value(s)
    local = {arg.arg for arg in method.args.args} | bound_names(method)
    if value is None or runs_code(value) or any(named(n, local) for n in walk(value)):
        return None
    text, kind = ast.get_source_segment(source, value), literal_type_name(value)
    return None if text is None or "\n" in text else f"{'' if kind is None else f': {kind}'} = {text}"


def empty_value(annotation: ast.expr) -> str | None:
    if isinstance(annotation, ast.BinOp) and is_none(annotation.right):
        return "None"
    return EMPTY.get(name_of(annotation.value if isinstance(annotation, ast.Subscript) else annotation))


def given_by_init(init: ast.FunctionDef, method: ast.FunctionDef, value: ast.expr | None) -> str | None:
    calls = [s.value for s in init.body if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)]
    receiver = (init.args.args[0].arg,)
    annotation = next((a.annotation for a in method.args.args if named(value, (a.arg,))), None)
    if annotation is None or not any(named(called_on(call, method.name), receiver) for call in calls):
        return None
    empty = empty_value(annotation)
    return None if empty is None else f": {tree_text(annotation)} = {empty}"


def set_in_init(source: str, at: tuple[int, int], name: str) -> tuple[int, str] | None:
    steps = path_to(ast.parse(source), at)
    held = next((s.stmt for s in steps if isinstance(s.stmt, ast.ClassDef)), None)
    method = next((s.stmt for s in steps if isinstance(s.stmt, ast.FunctionDef)), None)
    init = initializer(held) if held is not None else None
    if init is None or method is None or not init.args.args or not method.args.args:
        return None
    s, before = steps[-1].stmt, start_of(init)
    target = assigned_target(s) if isinstance(s, ast.Assign | ast.AnnAssign) else None
    text = own_value(source, method, s) or given_by_init(init, method, assigned_value(s))
    if text is None or not isinstance(target, ast.Attribute) or before.lineno == init.lineno:
        return None
    return before.lineno, f"{' ' * before.col_offset}{init.args.args[0].arg}.{name}{text}\n"


def late_field(cx: FnCtxt, e: ast.Attribute) -> Fix:
    message = f"assign `self.{e.attr}` in `__init__` first"
    found = set_in_init(cx.errors.text_at(e), start(e), e.attr)
    if found is None:
        return help_only(message)
    line = Span(found[0], 0, found[0], 0, span_of(e).file)
    return Fix(message, Applicability.UNSAFE, (Edit(line, found[1]),))
