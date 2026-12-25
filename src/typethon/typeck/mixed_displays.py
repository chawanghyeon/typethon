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
from typethon.syntax.annotation_parts import unquoted
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.loose_types import bare_containers, container_of
from typethon.syntax.rebinding import end, path_to, start
from typethon.syntax.walk import own_nodes, walk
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
    value = held.value if isinstance(held, ast.Assign | ast.Return) else None
    if held is None or value is None or not start(value) <= start(e) < end(value):
        return None
    written = shape(value)
    if written is None:
        return None
    if not all(is_json(cx, n) for n in walk(value)):
        return help_only("write a `@dataclass` class with a field for each key, as the values have different types")
    scope = next(step.parent for step in reversed(path) if isinstance(step.parent, FUNCTIONS))
    edit = annotated(held, scope, written) if isinstance(held, ast.Assign) else given_back(scope, written)
    if edit is None:
        return None
    place = f"{tree_text(held.targets[0])}{edit.content}" if isinstance(held, ast.Assign) else edit.content.strip()
    message = f"annotate `{place}`, whose values may be of any JSON type"
    span = replace(edit.span, file=span_of(e).file)
    return Fix(message, Applicability.UNSAFE, (replace(edit, span=span),), needs=(("typing", "Any"),))


def annotated(held: ast.Assign, scope: ast.AST, written: str) -> Edit | None:
    target = held.targets[0]
    stored = [start(n) for n in walk(scope) if isinstance(n, ast.expr) and same_place(target, n)]
    alone = len(held.targets) == 1 and isinstance(target, ast.Name | ast.Attribute)
    if not alone or min(stored, default=None) != start(target):
        return None
    return written_after(target, f": {written}")


def given_back(scope: ast.AST, written: str) -> Edit | None:
    if not isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef):
        return None
    given = [n.value for n in own_nodes(scope) if isinstance(n, ast.Return)]
    whole = [v for v in given if v is not None and not is_none(v)]
    if any(shape(v) != written for v in whole):
        return None
    result = written if len(whole) == len(given) else f"{written} | None"
    if scope.returns is None:
        return written_result(scope, result)
    kind = written.partition("[")[0]
    return replaced(scope.returns, result) if container_of(scope.returns) == kind and bare(scope.returns) else None


def bare(annotation: ast.expr) -> bool:
    return bool(bare_containers(unquoted(annotation)))
