import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.program import DerivedFn, Extern, Func
from typethon.middle.types import (
    JSON_VALUE,
    JSONV,
    NONE,
    DictT,
    Kind,
    ListT,
    Mode,
    SetT,
    Type,
    immutable,
    members_of,
    present,
)
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.astutil import operand_text, order_of, source_text
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import changes_part, is_place, leaves
from typethon.syntax.names import is_store, plain_names
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.any_paths import Path, steps_of
from typethon.typeck.assignments import binding
from typethon.typeck.copying import copy_fix
from typethon.typeck.lineage import typed_decl
from typethon.typeck.renames import in_its_place
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import named_variable

OWNED = (Kind.LOCAL, Kind.OWN)
LONGEST = 8
COPIERS = ("copy", "deepcopy")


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


def holds_table(cx: FnCtxt, t: Type) -> bool:
    return any(isinstance(m, DictT | ListT) or typed_decl(cx, m) is not None for m in members_of(present(t) or t))


def reaches(changed: Path, shared: Path) -> bool:
    pairs = zip(changed, shared, strict=False)
    return 0 < len(shared) <= len(changed) and all(a == b or a is None or b is None for a, b in pairs)


def item_steps(source: ast.expr) -> Path:
    call = method_call(source)
    viewed = call is not None and call[1].attr in ("values", "items")
    return steps_of(source) if viewed else [*steps_of(source), None]


def lent_paths(nodes: list[ast.AST]) -> dict[str, list[Path]]:
    lent: dict[str, list[Path]] = {}
    for n in nodes:
        target, value = binding(n)
        if target is None or value is None or not steps_of(value):
            continue
        given = steps_of(value) if isinstance(n, ast.Assign | ast.AnnAssign) else item_steps(value)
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
    if present(target) == JSONV or cx.types[e] != JSONV:
        return cx.types[e] != JSONV and any(map(is_place, leaves(e)))
    return holds_table(cx, target) and all(owned_name(cx, leaf) for leaf in leaves(e))


def owned_name(cx: FnCtxt, e: ast.expr) -> bool:
    var = named_variable(cx, e)
    return var is not None and var.kind in OWNED


def copied_table(cx: FnCtxt, e: ast.expr) -> bool:
    target = cx.value_reads.get(e)
    read = isinstance(cx.json_calls.get(e), Extern | DerivedFn) and e not in cx.taken_in
    return read and target is not None and target != JSONV and holds_table(cx, target)


def reject_changed_copies(cx: FnCtxt, func: Func) -> None:
    nodes = own_nodes(func.node)
    if JSON_VALUE in cx.classes:
        reject_outdated(cx, nodes)
        reject_stale_parts(cx, nodes)
    reject_changed_results(cx, nodes)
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


def from_outside(cx: FnCtxt, e: ast.expr) -> bool:
    made = cx.rewrites.get(e)
    held = cx.types.get(e, NONE)
    fresh = isinstance(e, ast.Call) and last_name(e.func) in COPIERS
    return (
        made is not None
        and cx.libraries.leads_outside(made.call)
        and isinstance(held, ListT | DictT | SetT)
        and not fresh
    )


def reject_changed_results(cx: FnCtxt, nodes: list[ast.AST]) -> None:
    bound = [(target, value) for target, value in map(binding, nodes) if target is not None and value is not None]
    taken = [(target, value) for target, value in bound if from_outside(cx, value)]
    changed = changed_paths(cx, nodes) if taken else []
    for target, value in taken:
        depths = [len(path) for path in changed if path[:1] == steps_of(target)]
        if depths:
            raise changed_result(target, value, max(depths) > 1)


def changed_result(target: ast.expr, value: ast.expr, inside: bool) -> CompileError:
    name, text = source_text(target), source_text(value)
    message = f"`{name}` is a copy of what a Python package gave, and changing it does not change the package's own"
    copied = f"copy.deepcopy({text})" if inside else f"{operand_text(value)}.copy()"
    return error_at(value, Code.SHARED_REFERENCE, message, copy_fix(value, copied))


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


def read_part(cx: FnCtxt, e: ast.expr) -> bool:
    computed = e in cx.rewrites or isinstance(e, ast.Call)
    return cx.types.get(e) == JSONV and computed and len(steps_of(e)) > 1


def looped_part(cx: FnCtxt, source: ast.expr) -> bool:
    return cx.types.get(source) == JSONV and bool(steps_of(source))


def reject_stale_parts(cx: FnCtxt, nodes: list[ast.AST]) -> None:
    changes = [place for place in changed_places(cx, nodes) if steps_of(place)]
    for n in nodes if changes else []:
        target, source = binding(n)
        looped = isinstance(n, ast.For)
        if (
            not isinstance(target, ast.Name)
            or source is None
            or not isinstance(n, ast.For | ast.Assign | ast.AnnAssign)
        ):
            continue
        if not (looped_part(cx, source) if looped else read_part(cx, source)):
            continue
        own = next((place for place in changes if steps_of(place)[0] == target.id), None)
        if own is not None and cx.types.get(target) == JSONV:
            raise changed_part(cx, own, target, source, looped)
        if any(goes_stale(place, source, target, n, nodes) for place in changes):
            raise changed_copy(target, source)


def reject_outdated(cx: FnCtxt, nodes: list[ast.AST]) -> None:
    held = {source: whole for source, whole in cx.any_copied if source.lineno > 0 and steps_of(source)}
    copies = [n for n in nodes if isinstance(n, ast.expr) and n in held]
    changes = [place for place in changed_places(cx, nodes) if steps_of(place)] if copies else []
    lent = lent_paths(nodes) if changes else {}
    for source in copies if changes else []:
        first, *rest = steps_of(source)
        paths = [[*base, *rest] for base in [[first], *lent.get(first or "", [])]]
        for change in changes:
            shared = any(reaches(steps_of(change), [*path, None] if held[source] else path) for path in paths)
            if shared and follows(change, source, nodes):
                raise shared_item(change, source)


def follows(change: ast.expr, copy: ast.expr, nodes: list[ast.AST]) -> bool:
    around = [n for n in nodes if isinstance(n, ast.For | ast.While) and holds(n, change)]
    return order_of(change) > order_of(copy) or any(holds(n, copy) for n in around)


def shared_item(change: ast.expr, source: ast.expr) -> CompileError:
    return error_at(
        change,
        Code.SHARED_REFERENCE,
        f"CPython shares the items of `{source_text(source)}` with the copy made of it on line {source.lineno}, "
        "so this change would show in both",
        help_only(f"copy the items there with `copy.deepcopy({source_text(source)})`, or make this change first"),
    )


def goes_stale(change: ast.expr, source: ast.expr, target: ast.Name, bound: ast.stmt, nodes: list[ast.AST]) -> bool:
    shared = item_steps(source) if isinstance(bound, ast.For) else steps_of(source)
    if len(steps_of(change)) < 2 or not reaches(steps_of(change), shared):
        return False
    reads = [n for n in nodes if isinstance(n, ast.Name) and n.id == target.id and isinstance(n.ctx, ast.Load)]
    around = [n for n in nodes if isinstance(n, ast.For | ast.While) and holds(n, change) and not holds(n, bound)]
    return any(order_of(read) > order_of(change) or any(holds(n, read) for n in around) for read in reads)


def holds(outer: ast.AST, inner: ast.AST) -> bool:
    return any(n is inner for n in walk(outer))


def changed_part(cx: FnCtxt, place: ast.expr, target: ast.Name, source: ast.expr, looped: bool) -> CompileError:
    name, text = source_text(target), source_text(source)
    advice = (
        f"loop over the positions, `for i in range(len({text})):`, and change `{text}[i]`"
        if looped
        else f"change it where it is stored, as `{text}[...]`"
    )
    held = f"an item of `{text}`" if looped else f"`{text}`"
    return error_at(
        place,
        Code.SHARED_REFERENCE,
        f"`{name}` is a copy of {held}, which CPython shares, so this change would not reach it",
        (None if looped else in_its_place(cx, target)) or help_only(advice),
    )
