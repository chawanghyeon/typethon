import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at
from typethon.middle.program import DerivedFn, Extern, Func
from typethon.middle.types import JSONV, NONE, DictT, Kind, ListT, Mode, Type, UnionT, immutable, present
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import changes_part, is_place, leaves
from typethon.syntax.names import is_store, plain_names
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.assignments import binding
from typethon.typeck.copying import copy_fix
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import named_variable

Path = list[str | None]
OWNED = (Kind.LOCAL, Kind.OWN)
LONGEST = 8


def shown_parts(e: ast.expr) -> list[ast.expr]:
    inner: list[ast.expr] = []
    if isinstance(e, ast.Dict):
        inner = e.values
    elif isinstance(e, ast.List | ast.Tuple | ast.Set):
        inner = e.elts
    elif isinstance(e, ast.ListComp | ast.SetComp):
        inner = [e.elt]
    elif isinstance(e, ast.DictComp | ast.Starred):
        inner = [e.value]
    elif isinstance(e, ast.IfExp):
        inner = [e.body, e.orelse]
    return [e, *(part for held in inner for part in shown_parts(held))]


def holds_table(t: Type) -> bool:
    kept = present(t)
    return any(isinstance(m, DictT | ListT) for m in (kept.members if isinstance(kept, UnionT) else (kept,)))


def key_step(key: ast.expr) -> str | None:
    return source_text(key) if isinstance(key, ast.Constant) else None


def steps_of(e: ast.expr) -> Path:
    if isinstance(e, ast.Name):
        return [e.id]
    if isinstance(e, ast.Attribute):
        outer, step = steps_of(e.value), f".{e.attr}"
    elif isinstance(e, ast.Subscript):
        outer, step = steps_of(e.value), key_step(e.slice)
    else:
        call = method_call(e)
        if call is None or call[1].attr not in ("get", "values", "items"):
            return []
        args = call[0].args
        outer, step = steps_of(call[1].value), key_step(args[0]) if args else None
    return [*outer, step] if outer else []


def reaches(changed: Path, shared: Path) -> bool:
    pairs = zip(changed, shared, strict=False)
    return 0 < len(shared) <= len(changed) and all(a == b or a is None or b is None for a, b in pairs)


def lent_paths(nodes: list[ast.AST]) -> dict[str, list[Path]]:
    lent: dict[str, list[Path]] = {}
    for n in nodes:
        target, value = binding(n)
        base = [] if target is None or value is None else steps_of(value)
        if target is None or not base:
            continue
        given = base if isinstance(n, ast.Assign | ast.AnnAssign) else [*base, None]
        for name in plain_names(filter(is_store, walk(target))):
            lent.setdefault(name, []).append(given)
    return lent


def note_shown(cx: FnCtxt, e: ast.expr, use: Mode) -> None:
    parts = shown_parts(e) if use is Mode.READ else []
    if len(parts) > 1:
        cx.shown.update(parts)


def note_taken(cx: FnCtxt, e: ast.expr, use: Mode) -> None:
    cx.taken_in.discard(e)
    if use is Mode.OWN and e not in cx.shown and takes_whole(cx, e):
        cx.taken_in.add(e)


def takes_whole(cx: FnCtxt, e: ast.expr) -> bool:
    target = cx.value_reads.get(e)
    if target is None or not isinstance(cx.json_calls.get(e), Extern | DerivedFn) or immutable(cx.types[e]):
        return False
    if present(target) == JSONV:
        return cx.types[e] != JSONV and any(map(is_place, leaves(e)))
    return holds_table(target) and all(owned_name(cx, leaf) for leaf in leaves(e))


def owned_name(cx: FnCtxt, e: ast.expr) -> bool:
    var = named_variable(cx, e)
    return var is not None and var.kind in OWNED


def copied_table(cx: FnCtxt, e: ast.expr) -> bool:
    target = cx.value_reads.get(e)
    read = isinstance(cx.json_calls.get(e), Extern | DerivedFn) and e not in cx.taken_in
    return read and target is not None and target != JSONV and holds_table(target)


def reject_changed_copies(cx: FnCtxt, func: Func) -> None:
    nodes = own_nodes(func.node)
    copied = [n for n in nodes if isinstance(n, ast.expr) and copied_table(cx, n)]
    if not copied:
        return
    changed = changed_paths(cx, nodes)
    for n in nodes:
        target, value = binding(n)
        if not isinstance(n, ast.Assign | ast.AnnAssign) or not isinstance(target, ast.Name) or value is None:
            continue
        for source in [part for part in leaves(value) if part in copied and steps_of(part)]:
            if any(reaches(path, steps_of(place)) for path in changed for place in (target, source)):
                raise changed_copy(target, source)


def changed_copy(target: ast.Name, source: ast.expr) -> CompileError:
    name, text = source_text(target), source_text(source)
    return error_at(
        source,
        Code.SHARED_REFERENCE,
        f"`{name}` is a copy of `{text}`, which CPython shares, and this function changes one of them",
        copy_fix(source, f"copy.deepcopy({text})"),
    )


def changed_paths(cx: FnCtxt, nodes: list[ast.AST]) -> list[Path]:
    lent, pending = lent_paths(nodes), [steps_of(place) for place in changed_places(cx, nodes)]
    found: list[Path] = []
    while pending:
        path = pending.pop()
        if not path or path in found or len(path) > LONGEST:
            continue
        found.append(path)
        pending += [[*base, *path[1:]] for base in lent.get(path[0] or "", [])]
    return found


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
