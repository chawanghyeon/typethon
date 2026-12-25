import ast
from dataclasses import replace

from typethon.diagnostics.errors import (
    Applicability,
    Edit,
    Fix,
    help_only,
    replaced,
    span_of,
    written_after,
    written_result,
)
from typethon.middle.types import JSONV, STR, DictT, ListT, Type
from typethon.syntax.annotation_parts import unquoted
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none, named, string_literal
from typethon.syntax.loose_types import bare_containers, container_of
from typethon.syntax.rebinding import end, path_to, start
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.state import FnCtxt

RECORD = "dict[str, Any]"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)
NOT_JSON = (ast.Set, ast.SetComp, ast.Lambda, ast.GeneratorExp, ast.Await)


def record_values(e: ast.expr) -> list[ast.expr] | None:
    if isinstance(e, ast.Dict):
        return e.values if all(k is None or string_literal(k) is not None for k in e.keys) else None
    if isinstance(e, ast.Call) and called_name(e) == "dict" and e.keywords and not e.args:
        return [k.value for k in e.keywords]
    return None


def is_record(e: ast.expr) -> bool:
    return record_values(e) is not None


def shape(e: ast.expr) -> str | None:
    if isinstance(e, ast.List):
        return f"list[{RECORD}]" if e.elts and all(map(is_record, e.elts)) else None
    values = record_values(e)
    if values is None:
        return None
    spread = isinstance(e, ast.Dict) and None in e.keys
    nested = len(values) > 1 and not spread and all(map(is_record, values))
    return f"dict[str, {RECORD}]" if nested else RECORD


def holds_json(cx: FnCtxt, value: ast.expr) -> bool:
    called = {n.func for n in walk(value) if isinstance(n, ast.Call)}
    return all(n in called or is_json(cx, n) for n in walk(value))


def record_type(cx: FnCtxt, e: ast.expr) -> Type | None:
    written = shape(e)
    if written is None or not holds_json(cx, e):
        return None
    record = DictT(STR, JSONV)
    return record if written == RECORD else ListT(record) if isinstance(e, ast.List) else DictT(STR, record)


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
    value = kept_value(held)
    if held is None or value is None or not start(value) <= start(e) < end(value):
        return None
    written = shape(value)
    if written is None:
        return None
    if not holds_json(cx, value):
        return help_only("write a `@dataclass` class with a field for each key, as the values have different types")
    scope = next(step.parent for step in reversed(path) if isinstance(step.parent, FUNCTIONS))
    filled = appended(held)
    if filled is not None:
        held, written = made_as_list(filled, scope), f"list[{written}]"
    target = held.targets[0] if isinstance(held, ast.Assign) else None
    edit = annotated(held, scope, written) if isinstance(held, ast.Assign) else given_back(held, scope, written)
    if edit is None:
        return None
    place = edit.content.strip() if target is None else f"{tree_text(target)}{edit.content}"
    message = f"annotate `{place}`, whose values may be of any JSON type"
    span = replace(edit.span, file=span_of(e).file)
    return Fix(message, Applicability.UNSAFE, (replace(edit, span=span),), needs=(("typing", "Any"),))


def stored_as_any(cx: FnCtxt, shown: ast.expr, value: ast.expr) -> Fix | None:
    return as_any(cx, shown) if holds_json(cx, value) else None


def appended(held: ast.stmt) -> ast.Name | None:
    call = held.value if isinstance(held, ast.Expr) else None
    if not isinstance(call, ast.Call) or not is_method(call, "append") or len(call.args) != 1:
        return None
    return call.func.value if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) else None


def kept_value(held: ast.stmt | None) -> ast.expr | None:
    if held is not None and appended(held) is not None and isinstance(held, ast.Expr):
        return held.value.args[0] if isinstance(held.value, ast.Call) else None
    return held.value if isinstance(held, ast.Assign | ast.Return) else None


def made_as_list(name: ast.Name, scope: ast.AST) -> ast.stmt | None:
    made = [n for n in own_nodes(scope) if isinstance(n, ast.Assign) and named(n.targets[0], (name.id,))]
    held = made and isinstance(made[0].value, ast.List) and all(map(is_record, made[0].value.elts))
    return made[0] if held and len(made) == 1 else None


def annotated(held: ast.Assign, scope: ast.AST, written: str) -> Edit | None:
    target = held.targets[0]
    stored = [start(n) for n in walk(scope) if isinstance(n, ast.expr) and same_place(target, n)]
    alone = len(held.targets) == 1 and isinstance(target, ast.Name | ast.Attribute)
    if not alone or min(stored, default=None) != start(target):
        return None
    return written_after(target, f": {written}")


def shape_given(value: ast.expr, scope: ast.AST) -> str | None:
    if not isinstance(value, ast.Name):
        return shape(value)
    stored = [n for n in own_nodes(scope) if named(n, (value.id,)) and isinstance(n.ctx, ast.Store)]
    made = [n for n in own_nodes(scope) if isinstance(n, ast.Assign) and n.targets[0] in stored]
    shapes = {shape(n.value) for n in made if len(n.targets) == 1}
    return shapes.pop() if len(made) == len(stored) and len(shapes) == 1 else None


def given_back(held: ast.stmt | None, scope: ast.AST, written: str) -> Edit | None:
    if held is None or not isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef):
        return None
    given = [n.value for n in own_nodes(scope) if isinstance(n, ast.Return)]
    whole = [v for v in given if v is not None and not is_none(v)]
    if any(shape_given(v, scope) != written for v in whole):
        return None
    result = written if len(whole) == len(given) else f"{written} | None"
    if scope.returns is None:
        return written_result(scope, result)
    kind = written.partition("[")[0]
    return replaced(scope.returns, result) if container_of(scope.returns) == kind and bare(scope.returns) else None


def bare(annotation: ast.expr) -> bool:
    return bool(bare_containers(unquoted(annotation)))
