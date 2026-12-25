import ast
from collections.abc import Iterable
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, Edit, Fix, replaced, span_of
from typethon.middle.types import FLOAT, INT
from typethon.syntax.calls import calls_builtin
from typethon.syntax.expressions import named
from typethon.syntax.rebinding import function_path, path_to, start
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.annotations import converted_fix, signed_literal
from typethon.typeck.state import FnCtxt


def written_as_float(s: ast.Assign | ast.AnnAssign) -> list[Edit]:
    fix = None if s.value is None or signed_literal(s.value) is None else converted_fix(s.value, INT, FLOAT)
    kind = s.annotation if isinstance(s, ast.AnnAssign) and named(s.annotation, ("int",)) else None
    typed = [] if kind is None else [replaced(kind, "float")]
    return [] if fix is None or (kind is None and isinstance(s, ast.AnnAssign)) else [*typed, *fix.edits]


def stores_of(target: ast.expr, name: str) -> bool:
    if isinstance(target, ast.Attribute):
        return target.attr == name and named(target.value, ("self",))
    return named(target, (name,))


def started_in(scope: ast.AST, name: str, inside: bool) -> list[Edit]:
    nodes = walk(scope) if inside else own_nodes(scope)
    given = [n for n in nodes if isinstance(n, ast.Assign | ast.AnnAssign)]
    held = [s for s in given if stores_of(s.targets[0] if isinstance(s, ast.Assign) else s.target, name)]
    return [edit for s in held for edit in written_as_float(s)]


def class_around(target: ast.Attribute, tree: ast.Module) -> ast.ClassDef | None:
    held = [step.parent for step in path_to(tree, start(target)) if isinstance(step.parent, ast.ClassDef)]
    return held[-1] if held and named(target.value, ("self",)) else None


def starts_as_float(cx: FnCtxt, target: ast.expr) -> Fix | None:
    text = cx.errors.text_at(target)
    if not text or not isinstance(target, ast.Name | ast.Attribute):
        return None
    tree = ast.parse(text)
    if isinstance(target, ast.Attribute):
        scope = class_around(target, tree)
        edits = [] if scope is None else started_in(scope, target.attr, True)
    else:
        path = function_path(tree, start(target))
        edits = started_in(path[0].parent, target.id, False) if path else []
    file = span_of(target).file
    made = tuple(replace(edit, span=replace(edit.span, file=file)) for edit in edits)
    return Fix(f"start it as a float: `{made[-1].content}`", Applicability.UNSAFE, made) if made else None


def whole_parts(cx: FnCtxt, e: ast.Call, name: str) -> list[ast.expr]:
    parts: list[ast.expr] = []
    for a in e.args:
        inner = isinstance(a, ast.Call) and calls_builtin(a, name) and start(a) == start(e)
        if inner and isinstance(a, ast.Call):
            parts += whole_parts(cx, a, name)
        elif cx.types.get(a) == INT:
            parts.append(a)
    return parts


def as_floats(cx: FnCtxt, parts: Iterable[ast.expr]) -> Fix | None:
    whole = [part for part in parts if signed_literal(part) is not None or cx.types.get(part) == INT]
    fixes = [converted_fix(part, INT, FLOAT) for part in whole]
    edits = tuple(edit for fix in fixes if fix is not None for edit in fix.edits)
    texts = ", ".join(f"`{edit.content}`" for edit in edits)
    which = "it" if len(edits) == 1 else "each"
    return Fix(f"make {which} a float: {texts}", Applicability.UNSAFE, edits) if edits else None


def all_floats(cx: FnCtxt, e: ast.Call, name: str) -> Fix | None:
    return as_floats(cx, whole_parts(cx, e, name))
