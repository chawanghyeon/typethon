import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, help_only, span_of
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import string_literal
from typethon.syntax.rebinding import end, path_to, start
from typethon.syntax.walk import walk
from typethon.typeck.state import FnCtxt

RECORD = "dict[str, Any]"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)
NOT_JSON = (ast.Set, ast.SetComp, ast.Lambda, ast.GeneratorExp, ast.Await)


def is_record(e: ast.expr) -> bool:
    return isinstance(e, ast.Dict) and all(k is None or string_literal(k) is not None for k in e.keys)


def shape(e: ast.expr) -> str | None:
    if isinstance(e, ast.List):
        return f"list[{RECORD}]" if e.elts and all(map(is_record, e.elts)) else None
    if not isinstance(e, ast.Dict) or not is_record(e):
        return None
    return f"dict[str, {RECORD}]" if len(e.values) > 1 and all(map(is_record, e.values)) else RECORD


def is_json(cx: FnCtxt, e: ast.AST) -> bool:
    if isinstance(e, ast.Call):
        return called_name(e) not in (*cx.classes, "set", "frozenset") and not is_method(e, "compile")
    if isinstance(e, ast.Constant):
        return not isinstance(e.value, bytes | complex)
    return not isinstance(e, NOT_JSON) and not (isinstance(e, ast.Name) and e.id in cx.funcs)


def is_method(e: ast.Call, name: str) -> bool:
    return isinstance(e.func, ast.Attribute) and e.func.attr == name


def same_place(a: ast.expr, b: ast.AST) -> bool:
    return isinstance(b, ast.Name | ast.Attribute) and ast.dump(a) == ast.dump(b)


def as_any(cx: FnCtxt, e: ast.expr) -> Fix | None:
    path = path_to(ast.parse(cx.errors.text_at(e)), start(e))
    held = path[-1].stmt if path else None
    if (
        not isinstance(held, ast.Assign)
        or len(held.targets) != 1
        or not start(held.value) <= start(e) < end(held.value)
    ):
        return None
    target, written = held.targets[0], shape(held.value)
    if written is None:
        return None
    if not all(is_json(cx, n) for n in walk(held.value)):
        return help_only("write a `@dataclass` class with a field for each key, as the values have different types")
    scope = next(step.parent for step in reversed(path) if isinstance(step.parent, FUNCTIONS))
    stored = [start(n) for n in walk(scope) if isinstance(n, ast.expr) and same_place(target, n)]
    if not isinstance(target, ast.Name | ast.Attribute) or min(stored, default=None) != start(target):
        return None
    line, column = end(target)
    edit = Edit(Span(line, column, line, column, span_of(e).file), f": {written}")
    message = f"annotate `{tree_text(target)}: {written}`, whose values may be of any JSON type"
    return Fix(message, Applicability.UNSAFE, (edit,), needs=(("typing", "Any"),))
