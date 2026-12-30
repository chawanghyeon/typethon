import ast
from dataclasses import replace

from typethon.diagnostics.errors import Fix, help_only, span_of
from typethon.diagnostics.private_names import written_tree
from typethon.middle.types import FLOAT, INT, Type, members_of
from typethon.syntax.shown import printed_in, prints_variable
from typethon.syntax.statements import assigned_targets
from typethon.syntax.walk import children, walk
from typethon.typeck.float_starts import PRINTS_FLOAT
from typethon.typeck.state import FnCtxt

SUMMED = ("len", "sum", "any", "all", "range")


def prints_field(cx: FnCtxt, node: ast.AST, name: str) -> bool:
    text = cx.errors.text_at(node)
    return bool(text) and any(
        isinstance(part, ast.Attribute) and part.attr == name for part in printed_in(written_tree(text))
    )


def binds(n: ast.AST) -> tuple[ast.expr, ast.expr] | None:
    if isinstance(n, ast.For | ast.comprehension):
        return n.target, n.iter
    if isinstance(n, ast.Assign | ast.AnnAssign) and n.value is not None:
        return assigned_targets(n)[0], n.value
    return None


def prints_made(cx: FnCtxt, node: ast.AST, cls: str) -> bool:
    tree = written_tree(cx.errors.text_at(node))
    pairs = [pair for n in walk(tree) if (pair := binds(n)) is not None]
    names = {cls}
    while grown := {n for target, value in pairs if held_names(value) & names for n in held_names(target)} - names:
        names |= grown
    return any(isinstance(part, ast.expr) and held_names(part) & names for part in printed_in(tree))


def held_names(e: ast.AST) -> set[str]:
    if isinstance(e, ast.Name):
        return {e.id}
    if isinstance(e, ast.Attribute | ast.Compare):
        return set()
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in SUMMED:
        return set()
    return {name for part in children(e) for name in held_names(part)}


def only_told(fix: Fix) -> Fix:
    return help_only(f"{fix.message}; {PRINTS_FLOAT}")


def parameter_name(cx: FnCtxt, called: str, i: int) -> str | None:
    init = cx.funcs.get(f"{called}.__init__")
    names = [p.name for p in init.params] if init is not None else [*cx.classes[called].fields]
    return names[i] if i < len(names) else None


def whole_argument(cx: FnCtxt, a: ast.expr, fix: Fix | None, wanted: Type, place: tuple[int, str]) -> Fix | None:
    i, called = place[0], place[1].strip("`")
    if fix is None or not fix.edits or FLOAT not in members_of(wanted) or cx.types.get(a) != INT:
        return fix
    if called in cx.classes:
        name = parameter_name(cx, called, i)
        if name is not None and (prints_field(cx, a, name) or prints_made(cx, a, called)):
            return only_told(fix)
        cx.whole_given[span_of(a)] = called
        return fix
    callee = cx.funcs.get(called)
    printed = callee is not None and i < len(callee.params) and prints_variable(callee.node, callee.params[i].name)
    return only_told(fix) if printed else fix


def tell_shown(cx: FnCtxt) -> None:
    shown = {span for span, name in cx.whole_given.items() if name in cx.shown_classes}
    cx.errors.found = [
        replace(d, fix=only_told(d.fix)) if d.span in shown and d.fix is not None and d.fix.edits else d
        for d in cx.errors.found
    ]
