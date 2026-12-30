import ast

from typethon.middle.program import Func
from typethon.middle.types import BOOL, FLOAT, INT, JSONV, STR, OptT, Type
from typethon.syntax.astutil import placed, whole_function
from typethon.syntax.calls import called_name, method_call
from typethon.syntax.expressions import is_none, leaves, string_literal
from typethon.syntax.walk import walk
from typethon.typeck.param_evidence import Evidence, literal_type
from typethon.typeck.state import FnCtxt, KeyUses

NAMED: dict[str, Type] = {"int": INT, "float": FLOAT, "str": STR}
EXACT_USES = (ast.FormattedValue, ast.Slice, ast.Subscript, ast.Call)


def joined(found: set[Type]) -> Type | None:
    if found == {INT, FLOAT}:
        return FLOAT
    return next(iter(found)) if len(found) == 1 and found <= {INT, FLOAT, STR, BOOL} else None


READS_A_KEY = ("get", "pop")


def key_read(e: ast.expr) -> str | None:
    if isinstance(e, ast.Subscript):
        return string_literal(e.slice)
    call = method_call(e)
    return (
        string_literal(call[0].args[0]) if call is not None and call[1].attr in READS_A_KEY and call[0].args else None
    )


def assigned_pairs(n: ast.AST) -> list[tuple[ast.expr, ast.expr]]:
    if isinstance(n, ast.Assign):
        return [(target, n.value) for target in n.targets]
    return [(n.target, n.value)] if isinstance(n, ast.AnnAssign) and n.value is not None else []


def entries_of(n: ast.AST) -> list[tuple[str | None, ast.expr]]:
    if isinstance(n, ast.Dict):
        return [(string_literal(k), v) for k, v in zip(n.keys, n.values, strict=True) if k is not None]
    if isinstance(n, ast.AugAssign):
        return [(key_read(n.target), placed(ast.Constant(0.0), n) if isinstance(n.op, ast.Div) else n.value)]
    if isinstance(n, ast.Call) and called_name(n) == "dict":
        return [(kw.arg, kw.value) for kw in n.keywords]
    return [(key_read(target), value) for target, value in assigned_pairs(n)]


def note_keys(made: KeyUses, func: Func, n: ast.AST) -> None:
    for key, value in entries_of(n):
        if key is not None:
            made.stored.setdefault(key, []).append((func, value))
    if isinstance(n, ast.Call) or (isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load)):
        read = key_read(n)
        if read is not None:
            made.read.setdefault(read, []).append((func, n))


def key_uses(cx: FnCtxt) -> KeyUses:
    if cx.key_uses is None:
        cx.key_uses = KeyUses()
        for func in [f for f in cx.funcs.values() if f.node.lineno >= 0]:
            for n in walk(whole_function(func.node)):
                note_keys(cx.key_uses, func, n)
    return cx.key_uses


class KeyEvidence:
    def __init__(self, cx: FnCtxt, key: str) -> None:
        self.cx, self.key, self.uses = cx, key, key_uses(cx)
        self.shared: dict[str, Evidence] = {}

    def of(self, func: Func) -> Evidence:
        return self.shared.get(func.name) or Evidence(self.cx, func, self.shared)

    def type_kept(self, absent: bool) -> Type | None:
        values = [(f, v) for f, v in self.uses.stored.get(self.key, []) if key_read(v) != self.key]
        held = [(value, self.of(func).type_of(value)) for func, value in values]
        none = any(isinstance(t, OptT) or any(map(is_none, leaves(value))) for value, t in held)
        if none and not absent:
            return None
        inner = [(v, t.inner if isinstance(t, OptT) else t) for v, t in held if not is_none(v)]
        known = {t for _, t in inner if t is not None and t != JSONV}
        worked_out = any(t in known and literal_type(self.cx, v) is None for v, t in inner)
        complete = bool(known) and all(t in known for _, t in inner)
        shown = set() if complete else self.types_read()
        return joined(known | shown) if complete or worked_out or shown else None

    def types_read(self) -> set[Type]:
        found = {t for func, read in self.uses.read.get(self.key, []) for t in self.shown_at(self.of(func), read)}
        return {t for t in found if t is not None}

    def shown_at(self, evidence: Evidence, read: ast.expr) -> list[Type | None]:
        exact = isinstance(evidence.parents.get(read), EXACT_USES)
        shown = [t for t in evidence.shown_by(read) if t == STR or (exact and t in (INT, FLOAT))]
        default = read.args[1] if isinstance(read, ast.Call) and len(read.args) == 2 else None
        given = [STR] if default is not None and string_literal(default) is not None else []
        return [*shown, *given, evidence.taken([read])]


def type_under_key(cx: FnCtxt, key: str, absent: bool = False) -> Type | None:
    asked = f"[{key!r}]"
    if asked in cx.looking:
        return None
    cx.looking.add(asked)
    try:
        return KeyEvidence(cx, key).type_kept(absent)
    finally:
        cx.looking.discard(asked)
