import ast
from collections.abc import Iterable, Sequence
from typing import NoReturn, TypeGuard

from typethon.diagnostics.errors import CompileError, span_of
from typethon.middle.function_names import INIT, PART_LOCAL
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.natives import PREFIX
from typethon.middle.program import DerivedFn, Extern, FnDef
from typethon.middle.special import CLASS_CONSTANT, MOVING, SHOWN_BY, method_of, reached_classes
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    ClassT,
    DictT,
    DynT,
    IterT,
    Kind,
    ListT,
    LitT,
    Mode,
    NamedT,
    OptT,
    Type,
    UnionT,
    fits,
    members_of,
    present,
    runtime_class,
)
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import annotated_fields, field_name
from typethon.syntax.expressions import access_path, compares_identity, int_literal, leaves, string_literal
from typethon.syntax.names import stores_among
from typethon.syntax.statements import assigned_value
from typethon.syntax.walk import Visitor, nodes_in, walk
from typethon.typeck.choices import Again
from typethon.typeck.lineage import of_library, typed_decl
from typethon.typeck.never_returns import doubt
from typethon.typeck.state import FnCtxt, Narrowed
from typethon.validate.builtin_names import BUILTINS

HELD = ".*"
MEMBERS = ".|"
EXCLUDED = ".!"
WIDENED = ".+"
NUMBER = f"{HELD}number"
STEPPING = ("next", "anext")
UNASKED = ("__eq__", "__lt__", "__format__", *SHOWN_BY)
NUMERIC = ("int", "float", "bool")
RAISED = ".$raised"
ONE_OF = ".$one_of"
ONLY_NONE = UnionT((NONE,))
KIND_TYPES: dict[str, Type] = {
    "dict": DictT(STR, JSONV),
    "list": ListT(JSONV),
    "str": STR,
    "int": INT,
    "float": FLOAT,
    "bool": BOOL,
    "tuple": JSONV,
}
TABLES = ("dict", "list")
SHOWN = (*TABLES, "int")
WHOLE = tuple(KIND_TYPES)
READS = {"isinstance": WHOLE, "type": WHOLE, "len": TABLES, "print": SHOWN, "str": SHOWN, "repr": SHOWN}
CHANGES = (
    "update",
    "append",
    "pop",
    "extend",
    "insert",
    "remove",
    "sort",
    "reverse",
    "clear",
    "setdefault",
    "popitem",
)


def held_members(cx: FnCtxt, value: ast.expr, t: Type) -> list[Type]:
    assert isinstance(t, OptT | UnionT)
    return possible(cx.narrowed, path_key(cx, value) or "", t)


def whole_path(key: str) -> str:
    return key.split(HELD)[0].split(EXCLUDED)[0].removesuffix(MEMBERS)


def read_by(f: ast.expr) -> tuple[str, ...]:
    if isinstance(f, ast.Attribute):
        return WHOLE if f.attr in ("copy", "deepcopy") else ()
    if not isinstance(f, ast.Name):
        return ()
    return WHOLE if f.id.startswith(PREFIX) else READS.get(f.id, ())


class KeptReads(Visitor):
    def __init__(self, kept: dict[ast.expr, tuple[str, ...]]) -> None:
        self.kept = kept

    def keep(self, e: ast.expr | None, kinds: tuple[str, ...]) -> None:
        for leaf in [] if e is None else leaves(e):
            if len(kinds) > len(self.kept.get(leaf, ())):
                self.kept[leaf] = kinds

    def keep_path(self, e: ast.expr) -> None:
        for part in access_path(e):
            self.keep(part, WHOLE)

    def visit_Call(self, node: ast.Call) -> None:
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in CHANGES:
            self.keep_path(f.value)
        elif isinstance(f, ast.Attribute) and f.attr == "get":
            self.keep(f.value, TABLES)
        for a in node.args:
            self.keep(a, read_by(f))
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if not isinstance(node.ctx, ast.Load):
            self.keep_path(node.value)
        elif not isinstance(node.slice, ast.Slice):
            self.keep(node.value, TABLES)
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        self.keep(node.left, WHOLE if compares_identity(node) else TABLES)
        for side in node.comparators:
            self.keep(side, TABLES)
        self.generic_visit(node)

    def visit_FormattedValue(self, node: ast.FormattedValue) -> None:
        if node.format_spec is None:
            self.keep(node.value, SHOWN)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign | ast.AnnAssign | ast.NamedExpr | ast.Return) -> None:
        self.keep(node.value, TABLES)
        self.generic_visit(node)

    visit_AnnAssign = visit_NamedExpr = visit_Return = visit_Assign


def tested_key(cx: FnCtxt, e: ast.expr) -> str | None:
    return path_key(cx, e) if cx.narrowed and names_path(e) else None


def any_held(cx: FnCtxt, e: ast.expr) -> Type | None:
    key = tested_key(cx, e)
    if key is None:
        return None
    scalar = all(f"{key}{EXCLUDED}{name}" in cx.narrowed for name in TABLES)
    return cx.narrowed.get(f"{key}{HELD}", JSONV if scalar else None)


def same_value(cx: FnCtxt, key: str, value: ast.expr) -> Narrowed:
    source = path_key(cx, value)
    if source is None:
        return {}
    known = {k: t for k, t in cx.narrowed.items() if k.startswith((f"{source}{HELD}", f"{source}{EXCLUDED}"))}
    return {f"{key}{k.removeprefix(source)}": t for k, t in known.items()}


def stays_any(cx: FnCtxt, e: ast.expr, t: Type) -> bool:
    node = cx.current().node
    if node.body[0] not in cx.scanned:
        cx.scanned.add(node.body[0])
        KeptReads(cx.kept).visit(node)
    return runtime_class(t) in cx.kept.get(e, ())


def is_opened(cx: FnCtxt, e: ast.expr) -> bool:
    t = any_held(cx, e)
    return t is not None and e not in cx.whole and not stays_any(cx, e, t)


def told_values(cx: FnCtxt, e: ast.expr) -> LitT | None:
    told = cx.narrowed.get(f"{cx.bindings.key(e)}{ONE_OF}") if isinstance(e, ast.Name) else None
    return told if isinstance(told, LitT) else None


def possible(narrowed: Narrowed, key: str, t: OptT | UnionT) -> list[Type]:
    found = narrowed.get(f"{key}{MEMBERS}")
    if isinstance(found, UnionT):
        return list(found.members)
    inner = t.inner if isinstance(t, OptT) else t
    return [*(inner.members if isinstance(inner, UnionT) else [inner]), *([NONE] if isinstance(t, OptT) else [])]


def known_none(cx: FnCtxt, e: ast.expr, names: Narrowed) -> bool:
    key = path_key(cx, e) if names_path(e) else None
    held = {**cx.narrowed, **names}
    return key is not None and key not in held and held.get(f"{key}{MEMBERS}") == ONLY_NONE


def iterator_of(it: ast.expr) -> ast.expr:
    return vars(it).get("iterated_by", it)


def within(key: str, roots: set[str | None], strict: bool) -> bool:
    path = whole_path(key)
    return any(root is not None and (path.startswith(root + ".") or (path == root and not strict)) for root in roots)


def is_part(e: ast.expr) -> TypeGuard[ast.Subscript]:
    if not isinstance(e, ast.Subscript) or int_literal(e.slice) is None:
        return False
    return is_part(e.value) or (isinstance(e.value, ast.Name) and e.value.id.startswith(PART_LOCAL))


def names_path(e: ast.expr) -> bool:
    return isinstance(e, ast.Name | ast.Attribute) or is_part(e)


def path_key(cx: FnCtxt, e: ast.expr) -> str | None:
    if isinstance(e, ast.NamedExpr):
        return path_key(cx, e.target)
    if isinstance(e, ast.Name):
        key = cx.bindings.key(e)
        return key if key in cx.current().vars else None
    if not isinstance(e, ast.Attribute | ast.Subscript):
        return None
    base = path_key(cx, e.value)
    step = None if base is None else step_of(cx, e, base)
    return None if step is None else f"{base}.{step}"


def step_of(cx: FnCtxt, e: ast.Attribute | ast.Subscript, base: str) -> str | int | None:
    if isinstance(e, ast.Attribute):
        return e.attr
    text = string_literal(e.slice)
    if text is None:
        return int_literal(e.slice) if is_part(e) else None
    decl = typed_decl(cx, declared_at(cx, base))
    return None if decl is None or decl.get(text) is None else text


def require_known_path(cx: FnCtxt, e: ast.expr) -> None:
    if cx.poisoned and path_key(cx, e) in cx.poisoned:
        raise CompileError()


def narrowed_type(cx: FnCtxt, e: ast.Name | ast.Attribute | ast.Subscript, t: Type) -> Type:
    key = path_key(cx, e)
    if key is None:
        return t
    tested = cx.narrowed.get(f"{key}{RAISED}")
    if e in cx.tested_objects and isinstance(tested, LitT):
        cx.unwrapped[e] = t
        return cx.libraries.object_type(str(tested.values[0]))
    if key not in cx.narrowed:
        doubt(cx, e, key)
        return t
    cx.unwrapped[e] = t
    return cx.narrowed[key]


def narrow(cx: FnCtxt, names: Narrowed) -> None:
    cx.narrowed.update(names)


def narrow_again(cx: FnCtxt, known: Narrowed) -> Narrowed:
    ended = {key: t for key, t in known.items() if key not in cx.narrowed}
    narrow(cx, ended)
    return ended


def forget(cx: FnCtxt, names: Iterable[str]) -> None:
    for key in names:
        cx.narrowed.pop(key, None)


def kill_paths(cx: FnCtxt, changed: set[str | None], lent: set[str | None]) -> None:
    keys = {k for k in cx.narrowed if within(k, changed, False) or within(k, lent, True)}
    forget(cx, keys)
    cx.unended = {at: name for at, name in cx.unended.items() if not within(at[1], changed, False)}
    if cx.killed:
        cx.killed[-1] |= keys


def program_method(cx: FnCtxt, name: str) -> bool:
    fields = [f for c in cx.classes.values() for f in c.fields]
    records = [field_name(f) for node in cx.record_nodes.values() for f in annotated_fields(node)]
    return name in fields or name in records or any(func.endswith((f".{name}", f"__{name}")) for func in cx.funcs)


def runs_method(cx: FnCtxt, made: ast.expr) -> bool:
    target = cx.calls.get(made) if isinstance(made, ast.Call) else None
    func = cx.funcs.get(target.name) if isinstance(target, FnDef) else None
    return func is not None and not of_library(func) and CLASS_CONSTANT not in vars(func.node)


def runs_made(cx: FnCtxt, made: ast.expr) -> bool:
    if isinstance(made, ast.Call) and isinstance(cx.calls.get(made), FnDef):
        return runs_method(cx, made)
    return any(runs_code(cx, part) for part in walk(made))


def steps_iterator(cx: FnCtxt, read: Iterable[ast.expr]) -> bool:
    return any(isinstance(cx.types.get(iterator_of(e)), IterT) for e in read)


def asks_objects(cx: FnCtxt, given: list[ast.expr]) -> bool:
    types = [t for t in map(cx.types.get, given) if t is not None]
    owners = {name for t in types for name in reached_classes(cx.classes, t)}
    found = [method_of(cx.funcs, owner, name) for owner in owners for name in UNASKED]
    return any(method is not None and not of_library(method) for method in found)


def runs_call(cx: FnCtxt, n: ast.Call) -> bool:
    name, target = called_name(n), cx.calls.get(n)
    if name in STEPPING or target is Intrinsic.CALL or isinstance(target, FnDef):
        return True
    if target is None and name not in BUILTINS:
        return not isinstance(n.func, ast.Attribute) or program_method(cx, n.func.attr)
    given = [*n.args, *([n.func.value] if isinstance(n.func, ast.Attribute) else [])]
    hooked = isinstance(target, DerivedFn) and (target.runs or bool(target.reaches))
    asks = isinstance(target, Intrinsic | Extern | DerivedFn) and target not in MOVING
    return hooked or steps_iterator(cx, given) or (asks and asks_objects(cx, given))


def runs_code(cx: FnCtxt, n: ast.AST) -> bool:
    if isinstance(n, ast.For | ast.comprehension):
        return steps_iterator(cx, [n.iter, *(n.iter.args if isinstance(n.iter, ast.Call) else [])])
    if not isinstance(n, ast.expr):
        return False
    rewrite, truth = cx.rewrites.get(n), cx.truths.get(n)
    if isinstance(n, ast.Await | ast.Yield | ast.YieldFrom) or (truth is not None and runs_method(cx, truth.call)):
        return True
    if rewrite is not None:
        return runs_made(cx, rewrite.call)
    if isinstance(n, ast.Call):
        return runs_call(cx, n)
    sides = [n.left, *n.comparators] if isinstance(n, ast.Compare) else []
    return asks_objects(cx, [n.value] if isinstance(n, ast.FormattedValue) else sides)


def declared_at(cx: FnCtxt, key: str) -> Type | None:
    root, *steps = key.split(".")
    var = cx.current().vars.get(root)
    t = None if var is None else var.type
    for step in steps:
        t = present(t)
        held = cx.classes.get(t.name) if isinstance(t, ClassT | DynT) else None
        fields = dict(zip(t.names, t.elems, strict=True)) if isinstance(t, NamedT) else held.fields if held else {}
        t = fields.get(step)
    return t


def changed_elsewhere(cx: FnCtxt, root: str) -> bool:
    func = cx.current()
    var = func.vars.get(root)
    shared = var is not None and (var.kind is Kind.GLOBAL or func.name == INIT) and root in cx.module.rebound
    return shared or any(p.name == root and p.captured and p.mode is Mode.INOUT for p in func.params)


def left_by(cx: FnCtxt, body: list[ast.stmt], known: Narrowed) -> Narrowed:
    if not body:
        return known
    saved, cx.narrowed = cx.narrowed, dict(known)
    cx.killed.append(set())
    assumed = stable_keys(cx, body)
    kill_assigned(cx, body, lent=True)
    forget(cx, assumed)
    cx.killed.pop()
    left, cx.narrowed = cx.narrowed, saved
    return left


def run_endings(cx: FnCtxt, loops: int) -> None:
    for ending in reversed(cx.endings):
        if ending.loops >= loops:
            ending.states.append(dict(cx.narrowed))
            cx.narrowed = left_by(cx, ending.body, cx.narrowed)


def every_value(cx: FnCtxt, key: str, t: Type) -> Type | None:
    declared = present(declared_at(cx, key)) if isinstance(t, LitT) else None
    every = [] if declared is None else members_of(declared)
    return next((m for m in every if isinstance(m, LitT) and m == t and not fits(m, t)), None)


def shared_picks(cx: FnCtxt, known: Narrowed) -> Narrowed:
    picked = {k: every_value(cx, k, t) for k, t in known.items()}
    return {k: t for k, t in picked.items() if t is not None and changed_elsewhere(cx, k.partition(".")[0])}


def ended_by(cx: FnCtxt, known: Narrowed, nodes: Sequence[ast.AST]) -> Narrowed:
    found = shared_picks(cx, known)
    if not found or any(span_of(n) in cx.choices.ended for n in nodes[:1]):
        return found
    return found if any(runs_code(cx, n) for n in nodes) else {}


def widen(cx: FnCtxt, ended: Narrowed) -> None:
    left = {k: t for k, t in ended.items() if k in cx.narrowed}
    if not left:
        return
    roots: set[str | None] = {*left}
    below = {k for k in cx.narrowed if within(k, roots, True)}
    forget(cx, below)
    narrow(cx, left)
    if cx.killed:
        cx.killed[-1] |= below | {f"{k}{WIDENED}" for k in left}


def outside(cx: FnCtxt, saved: Narrowed, killed: set[str]) -> Narrowed:
    kept = {k: t for k, t in saved.items() if k not in killed}
    whole = {k: every_value(cx, k, t) for k, t in kept.items() if f"{k}{WIDENED}" in killed}
    return kept | {k: t for k, t in whole.items() if t is not None}


def end_picked(cx: FnCtxt, n: ast.AST) -> None:
    widen(cx, ended_by(cx, cx.narrowed, [n]))


def end_made(cx: FnCtxt, made: ast.Call) -> None:
    if runs_method(cx, made):
        widen(cx, shared_picks(cx, cx.narrowed))


def refilled(cx: FnCtxt, nodes: Iterable[ast.AST]) -> set[str | None]:
    return {path_key(cx, n) for n in nodes if isinstance(n, ast.expr) and n in cx.refilled}


def refilled_again(cx: FnCtxt, body: Sequence[ast.AST]) -> set[str | None]:
    return {key for at, key in cx.choices.refilled if at == span_of(body[0])}


def untouched(cx: FnCtxt, body: Sequence[ast.AST]) -> Narrowed:
    if not cx.narrowed:
        return {}
    ended, again = ended_by(cx, cx.narrowed, nodes_in(body)), refilled_again(cx, body)
    return {k: t for k, t in cx.narrowed.items() if k not in ended and not within(k, again, False)}


def verify_untouched(cx: FnCtxt, body: Sequence[ast.AST], known: Narrowed) -> None:
    nodes = nodes_in(body) if known else []
    changed, ended = refilled(cx, nodes), ended_by(cx, known, nodes)
    if ended:
        cx.choices.ended.add(span_of(body[0]))
    if any(within(k, changed, False) for k in known):
        cx.choices.refilled |= {(span_of(body[0]), key) for key in changed}
        raise Again()
    if ended:
        raise Again()


def stable_keys(cx: FnCtxt, body: Sequence[ast.AST]) -> Narrowed:
    if span_of(body[0]) in cx.choices.unstable:
        return {}
    stored = {stored_key(cx, n) for n in places_stored(nodes_in(body))}
    return {k: t for k, t in cx.narrowed.items() if k in stored}


def verify_stable(cx: FnCtxt, body: list[ast.stmt], stable: Narrowed, ends: list[Narrowed | None]) -> None:
    held = [end for end in ends if end is not None]
    if any(end.get(key) != t or not fits(end[key], t) for key, t in stable.items() for end in held):
        doubt_stable(cx, body)


def doubt_stable(cx: FnCtxt, body: list[ast.stmt]) -> NoReturn:
    cx.choices.unstable.add(span_of(body[0]))
    raise Again()


def places_stored(nodes: list[ast.AST]) -> list[ast.Name | ast.Attribute | ast.Subscript]:
    items = [n for n in nodes if isinstance(n, ast.Subscript) and not isinstance(n.ctx, ast.Load)]
    return [*stores_among(nodes), *items]


def changed_whole(cx: FnCtxt, nodes: list[ast.AST]) -> set[str | None]:
    updated = {n.target for n in nodes if isinstance(n, ast.AugAssign)}
    return {stored_key(cx, n) for n in places_stored(nodes) if n not in updated} | refilled(cx, nodes)


def kill_assigned(cx: FnCtxt, body: Sequence[ast.AST], lent: bool = False) -> None:
    stable = stable_keys(cx, body) if lent else {}
    again = refilled_again(cx, body) if lent else set()
    nodes = nodes_in(body)
    ended = ended_by(cx, cx.narrowed, nodes)
    calls = [n for n in nodes if isinstance(n, ast.Call)]
    receivers = [n.func.value for n in calls if isinstance(n.func, ast.Attribute)]
    values = [value for value in map(assigned_value, nodes) if value is not None]
    given = [*(a for n in calls for a in n.args), *receivers, *values] if lent else []
    kill_paths(cx, changed_whole(cx, nodes) | again, {path_key(cx, a) for a in given})
    widen(cx, ended)
    narrow(cx, stable)


def outlasting(cx: FnCtxt, known: Narrowed, e: ast.expr) -> Narrowed:
    nodes = nodes_in([e])
    changed = changed_whole(cx, nodes)
    return {k: t for k, t in {**known, **ended_by(cx, known, nodes)}.items() if not within(k, changed, False)}


def stored_key(cx: FnCtxt, e: ast.Name | ast.Attribute | ast.Subscript) -> str | None:
    if isinstance(e, ast.Name):
        return cx.bindings.key(e)
    return path_key(cx, e)
