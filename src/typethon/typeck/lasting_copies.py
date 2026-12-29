import ast
from collections.abc import Iterator
from dataclasses import replace

from typethon.diagnostics.errors import help_only
from typethon.middle.program import Func
from typethon.middle.special import family, reached_types
from typethon.middle.types import NONE, ClassT, DynT, Kind, Mode, Type, immutable
from typethon.syntax.astutil import order_of
from typethon.syntax.expressions import access_path, changes_part
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.assignments import binding
from typethon.typeck.state import FnCtxt

FRESH = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp, ast.Call)
LENT = (Kind.BORROW, Kind.LOOP, Kind.READ, Kind.INOUT, Kind.GLOBAL)
CHANGING = ("append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse", "add", "discard", "update")
CHANGERS = (*CHANGING, "setdefault", "popitem", "appendleft", "popleft")
LATER = "only where no later change of it has to show in both places"


def changed_places(cx: FnCtxt, nodes: list[ast.AST]) -> list[ast.expr]:
    places: list[ast.expr] = []
    for n in nodes:
        if isinstance(n, ast.expr) and cx.uses.get(n) is Mode.INOUT:
            places.append(n)
        elif changes_part(n):
            places.append(n.value)
        elif isinstance(n, ast.AugAssign) and not immutable(cx.types.get(n.target, NONE)):
            places.append(n.target)
    return places


def changed_unseen(cx: FnCtxt, n: ast.AST) -> bool:
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
        return n.func.attr in CHANGERS and n.func.value not in cx.types
    return changes_part(n) and n.value not in cx.types


def made_here(nodes: list[ast.AST], place: ast.expr) -> bool:
    if not isinstance(place, ast.Name):
        return False
    bound = [value for target, value in map(binding, nodes) if isinstance(target, ast.Name) and target.id == place.id]
    return bool(bound) and all(isinstance(value, FRESH) for value in bound)


def changes_in(cx: FnCtxt, func: Func) -> Iterator[list[Type]]:
    nodes = own_nodes(func.node)
    for place in changed_places(cx, nodes):
        path = [cx.types.get(part, NONE) for part in access_path(place)]
        if path and not made_here(nodes, place):
            yield path


def related(cx: FnCtxt, a: Type, b: Type) -> bool:
    if not isinstance(a, ClassT | DynT) or not isinstance(b, ClassT | DynT):
        return a == b
    return not set(family(cx.classes, a)).isdisjoint(family(cx.classes, b))


def lent_root(cx: FnCtxt, func: Func, path: list[Type]) -> Type | None:
    kinds = {var.kind for var in func.vars.values() if var.type == path[0]}
    return path[0] if kinds & set(LENT) else None


def shows_in_both(cx: FnCtxt, func: Func, path: list[Type], shared: Type) -> bool:
    if any(related(cx, part, shared) for part in path):
        return True
    root = lent_root(cx, func, path)
    return root is not None and any(related(cx, root, part) for part in reached_types(cx.classes, shared))


def is_name_of(n: ast.AST, name: str) -> bool:
    return isinstance(n, ast.Name) and n.id == name


def read_beside(func: Func, source: ast.expr) -> bool:
    root, nodes = access_path(source)[0], own_nodes(func.node)
    if not isinstance(root, ast.Name) or not made_here(nodes, root):
        return True
    loops = [n for n in nodes if isinstance(n, ast.For | ast.AsyncFor | ast.While) and source in walk(n)]
    around = [n for loop in loops for n in walk(loop) if not made_in(loop, root)]
    reads = [n for n in nodes if is_name_of(n, root.id) and order_of(n) > order_of(source)]
    return bool(reads) or any(is_name_of(n, root.id) and n is not root for n in around)


def made_in(loop: ast.AST, root: ast.Name) -> bool:
    return made_here(list(walk(loop)), root)


def withhold_copies(cx: FnCtxt) -> None:
    asked = [d for d in cx.errors.found if d.fix is not None and d.fix.copies]
    if not asked:
        return
    written = [f for f in cx.funcs.values() if f.node.lineno > 0]
    failed = [f for f in written if f.node in cx.errors.broken or f.name not in cx.checked]
    unseen = any(changed_unseen(cx, n) for f in failed for n in walk(f.node))
    changes = [(f, path) for f in written for path in changes_in(cx, f)]
    for i, d in enumerate(cx.errors.found):
        copies = d.fix.copies if d.fix is not None else ()
        if d.fix is not None and any(
            unseen or any(shows_in_both(cx, f, path, t) for f, path in changes) for t in copies if isinstance(t, Type)
        ):
            cx.errors.found[i] = replace(d, fix=help_only(f"{d.fix.message}, {LATER}"))
