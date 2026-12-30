import ast
from collections.abc import Iterable, Sequence
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, Edit, Fix, help_only, replaced, span_of
from typethon.diagnostics.private_names import written_tree
from typethon.middle.types import FLOAT, INT
from typethon.syntax.astutil import placed, source_text, tree_text
from typethon.syntax.calls import calls_builtin
from typethon.syntax.expressions import named, signed_literal
from typethon.syntax.rebinding import function_path, path_to, start
from typethon.syntax.shown import column_stays_inside, items_stay_inside, may_stay_whole, prints_result
from typethon.syntax.statements import assigned_targets, paired
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.annotations import converted_fix
from typethon.typeck.state import FnCtxt

PRINTS_FLOAT = "a whole number then prints as `3.0`, so `round` it or give it a format where that matters"
Store = ast.Assign | ast.AnnAssign


def written_together(s: ast.Assign, target: str, value: str) -> list[Edit]:
    if not all(isinstance(t, ast.Name | ast.Attribute) for t in s.targets):
        return []
    places = [tree_text(t) for t in s.targets]
    values = [value if place == target else tree_text(s.value) for place in places]
    return [replaced(s, f"{', '.join(places)} = {', '.join(values)}")]


def is_whole(s: Store) -> bool:
    return s.value is not None and signed_literal(s.value) is not None


def written_as_float(s: Store, target: str) -> list[Edit]:
    fix = None if s.value is None else converted_fix(s.value, INT, FLOAT)
    edits = [] if fix is None else list(fix.edits)
    if isinstance(s, ast.AnnAssign):
        return [replaced(s.annotation, "float"), *edits] if named(s.annotation, ("int",)) else []
    if not is_whole(s):
        return []
    return written_together(s, target, edits[0].content) if len(s.targets) > 1 else edits


def own_part(s: Store, place: str) -> Store:
    pairs = paired(s.targets[0], s.value) if isinstance(s, ast.Assign) and len(s.targets) == 1 else None
    own = [(target, value) for target, value in pairs or [] if tree_text(target) == place]
    return placed(ast.Assign([own[0][0]], own[0][1]), s) if len(own) == 1 else s


def says_float(s: Store) -> bool:
    return isinstance(s, ast.AnnAssign) and s.value is None and named(s.annotation, ("float",))


def started_in(scope: ast.AST, target: ast.Name | ast.Attribute) -> list[Edit]:
    field, place = isinstance(target, ast.Attribute), tree_text(target)
    body = scope.body if isinstance(scope, ast.ClassDef) else []
    declared = {s: target.attr for s in body} if isinstance(target, ast.Attribute) else {}
    given = [n for n in (walk(scope) if field else own_nodes(scope)) if isinstance(n, ast.Assign | ast.AnnAssign)]
    parts = [own_part(s, place) for s in given if not says_float(s)]
    held = [s for s in parts if declared.get(s, place) in map(tree_text, assigned_targets(s))]
    held.sort(key=start)
    made = [(s, written_as_float(s, place)) for s in held]
    if any(not edits and (s is held[0] or isinstance(s, ast.AnnAssign) or is_whole(s)) for s, edits in made):
        return []
    return [edit for _, edits in made for edit in edits]


def class_around(target: ast.Attribute, tree: ast.Module) -> ast.ClassDef | None:
    held = [step.parent for step in path_to(tree, start(target)) if isinstance(step.parent, ast.ClassDef)]
    return held[-1] if held and named(target.value, ("self",)) else None


def starts_as_float(cx: FnCtxt, target: ast.expr) -> Fix | None:
    text = cx.errors.text_at(target)
    if not text or not isinstance(target, ast.Name | ast.Attribute):
        return None
    tree = written_tree(text)
    if isinstance(target, ast.Attribute):
        scope = class_around(target, tree)
        edits = [] if scope is None else started_in(scope, target)
    else:
        path = function_path(tree, start(target))
        edits = started_in(path[0].parent, target) if path else []
    if not edits:
        return None
    file, message = span_of(target).file, f"start it as a float: `{edits[-1].content}`"
    if isinstance(target, ast.Name) and may_stay_whole(tree, target):
        return help_only(f"{message}; {PRINTS_FLOAT}")
    made = tuple(replace(edit, span=replace(edit.span, file=file)) for edit in edits)
    return Fix(message, Applicability.UNSAFE, made)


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
    fix, text = as_floats(cx, whole_parts(cx, e, name)), cx.errors.text_at(e)
    if fix is None or not text or not prints_result(written_tree(text), start(e), source_text(e)):
        return fix
    return help_only(f"{fix.message}; {PRINTS_FLOAT}")


def floats_in_rows(cx: FnCtxt, rows: list[ast.Tuple], columns: list[int]) -> Fix | None:
    fix = as_floats(cx, [row.elts[i] for row in rows for i in columns])
    text = cx.errors.text_at(rows[0]) if rows else None
    if fix is None or not text:
        return fix
    tree = written_tree(text)
    if all(column_stays_inside(tree, start(rows[0]), i) for i in columns):
        return fix
    return help_only(f"{fix.message}; {PRINTS_FLOAT}")


def floats_in_display(cx: FnCtxt, e: ast.expr, items: Sequence[ast.expr]) -> Fix | None:
    fix, text = as_floats(cx, items), cx.errors.text_at(e)
    if fix is None or not text or items_stay_inside(written_tree(text), start(e)):
        return fix
    return help_only(f"{fix.message}; {PRINTS_FLOAT}")
