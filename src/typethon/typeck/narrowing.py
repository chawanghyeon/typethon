import ast
from collections.abc import Iterable, Sequence
from typing import NoReturn

from typethon.diagnostics.errors import CompileError, span_of
from typethon.middle.natives import PREFIX
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    DictT,
    ListT,
    LitT,
    OptT,
    Type,
    UnionT,
    fits,
    runtime_class,
)
from typethon.syntax.expressions import access_path, compares_identity, leaves
from typethon.syntax.names import stores_among
from typethon.syntax.statements import assigned_value
from typethon.syntax.walk import Visitor, nodes_in
from typethon.typeck.choices import Again
from typethon.typeck.never_returns import doubt
from typethon.typeck.state import FnCtxt, Narrowed

HELD = ".*"
MEMBERS = ".|"
EXCLUDED = ".!"
NUMBER = f"{HELD}number"
NUMERIC = ("int", "float", "bool")
RAISED = ".$raised"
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
    return path_key(cx, e) if cx.narrowed and isinstance(e, ast.Name | ast.Attribute) else None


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


def possible(narrowed: Narrowed, key: str, t: OptT | UnionT) -> list[Type]:
    found = narrowed.get(f"{key}{MEMBERS}")
    if isinstance(found, UnionT):
        return list(found.members)
    inner = t.inner if isinstance(t, OptT) else t
    return [*(inner.members if isinstance(inner, UnionT) else [inner]), *([NONE] if isinstance(t, OptT) else [])]


def known_none(cx: FnCtxt, e: ast.expr, names: Narrowed) -> bool:
    key = path_key(cx, e) if isinstance(e, ast.Name | ast.Attribute) else None
    held = {**cx.narrowed, **names}
    return key is not None and key not in held and held.get(f"{key}{MEMBERS}") == ONLY_NONE


def within(key: str, roots: set[str | None], strict: bool) -> bool:
    path = whole_path(key)
    return any(root is not None and (path.startswith(root + ".") or (path == root and not strict)) for root in roots)


def path_key(cx: FnCtxt, e: ast.expr) -> str | None:
    if isinstance(e, ast.NamedExpr):
        return path_key(cx, e.target)
    if isinstance(e, ast.Name):
        key = cx.bindings.key(e)
        return key if key in cx.current().vars else None
    if isinstance(e, ast.Attribute):
        base = path_key(cx, e.value)
        return None if base is None else f"{base}.{e.attr}"
    return None


def require_known_path(cx: FnCtxt, e: ast.expr) -> None:
    if cx.poisoned and path_key(cx, e) in cx.poisoned:
        raise CompileError()


def narrowed_type(cx: FnCtxt, e: ast.Name | ast.Attribute, t: Type) -> Type:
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


def forget(cx: FnCtxt, names: Iterable[str]) -> None:
    for key in names:
        cx.narrowed.pop(key, None)


def kill_paths(cx: FnCtxt, changed: set[str | None], lent: set[str | None]) -> None:
    keys = {k for k in cx.narrowed if within(k, changed, False) or within(k, lent, True)}
    forget(cx, keys)
    cx.unended = {at: name for at, name in cx.unended.items() if not within(at[1], changed, False)}
    if cx.killed:
        cx.killed[-1] |= keys


def stable_keys(cx: FnCtxt, body: Sequence[ast.AST]) -> Narrowed:
    if span_of(body[0]) in cx.choices.unstable:
        return {}
    stored = {stored_key(cx, n) for n in stores_among(nodes_in(body))}
    return {k: t for k, t in cx.narrowed.items() if k in stored}


def verify_stable(cx: FnCtxt, body: list[ast.stmt], stable: Narrowed, ends: list[Narrowed | None]) -> None:
    held = [end for end in ends if end is not None]
    if any(end.get(key) != t or not fits(end[key], t) for key, t in stable.items() for end in held):
        doubt_stable(cx, body)


def doubt_stable(cx: FnCtxt, body: list[ast.stmt]) -> NoReturn:
    cx.choices.unstable.add(span_of(body[0]))
    raise Again()


def kill_assigned(cx: FnCtxt, body: Sequence[ast.AST], lent: bool = False) -> None:
    stable = stable_keys(cx, body) if lent else {}
    nodes = nodes_in(body)
    updated = {n.target for n in nodes if isinstance(n, ast.AugAssign)}
    changed = {stored_key(cx, n) for n in stores_among(nodes) if n not in updated}
    calls = [n for n in nodes if isinstance(n, ast.Call)]
    receivers = [n.func.value for n in calls if isinstance(n.func, ast.Attribute)]
    values = [value for value in map(assigned_value, nodes) if value is not None]
    given = [*(a for n in calls for a in n.args), *receivers, *values] if lent else []
    kill_paths(cx, changed, {path_key(cx, a) for a in given})
    narrow(cx, stable)


def outlasting(cx: FnCtxt, known: Narrowed, e: ast.expr) -> Narrowed:
    stored = {stored_key(cx, n) for n in stores_among(nodes_in([e]))}
    return {key: t for key, t in known.items() if not within(key, stored, False)}


def stored_key(cx: FnCtxt, e: ast.Name | ast.Attribute) -> str | None:
    if isinstance(e, ast.Name):
        return cx.bindings.key(e)
    return path_key(cx, e)
