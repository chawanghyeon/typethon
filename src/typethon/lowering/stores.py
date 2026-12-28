import ast
from collections.abc import Callable

from typethon.diagnostics.errors import Span, span_of
from typethon.lowering.unpacking import Reads
from typethon.middle.function_names import KEY_LOCAL
from typethon.syntax.astutil import placed
from typethon.syntax.calls import is_method
from typethon.syntax.expressions import access_path
from typethon.syntax.names import names_of
from typethon.syntax.statements import Stored, stores_part
from typethon.syntax.walk import copied, walk

BODIES = ("body", "orelse", "finalbody")
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def bodies_of(s: ast.stmt) -> list[list[ast.stmt]]:
    inner = [getattr(s, field) for field in BODIES if isinstance(getattr(s, field, None), list)]
    handlers = [handler.body for handler in getattr(s, "handlers", [])]
    return [*inner, *handlers, *(case.body for case in getattr(s, "cases", []))]


def subscripts_of(target: ast.expr) -> list[ast.Subscript]:
    found: list[ast.Subscript] = []
    while isinstance(target, ast.Attribute | ast.Subscript):
        found += [target] if isinstance(target, ast.Subscript) else []
        target = target.value
    return found[::-1]


def appended(s: ast.stmt) -> ast.Call | None:
    call = s.value if isinstance(s, ast.Expr) else None
    if isinstance(call, ast.Call) and is_method(call, "append") and len(call.args) == 1:
        return call
    return None


def stored_name(s: ast.stmt) -> ast.Name | None:
    call = appended(s)
    if isinstance(s, ast.Assign | ast.AnnAssign) and stores_part(s):
        value = s.value
    else:
        value = None if call is None else call.args[0]
    return value if isinstance(value, ast.Name) else None


def stored_into(s: ast.stmt) -> ast.expr:
    if isinstance(s, ast.AnnAssign):
        return s.target
    if isinstance(s, ast.Assign):
        return s.targets[0]
    call = appended(s)
    assert call is not None and isinstance(call.func, ast.Attribute)
    return call.func.value


class Stores:
    def __init__(self, fresh: Callable[[], str], reads: Reads) -> None:
        self.fresh = fresh
        self.reads = reads
        self.found: dict[Span, Stored] = {}

    def settle(self, body: list[ast.stmt]) -> None:
        settled: list[ast.stmt] = []
        for s in body:
            for inner in bodies_of(s):
                self.settle(inner)
            name = stored_name(s)
            if name is not None:
                self.keep(s, name)
                settled += self.keys_first(s, name)
            settled.append(s)
        body[:] = settled

    def keep(self, s: ast.stmt, name: ast.Name) -> None:
        target = stored_into(s)
        parts = subscripts_of(target)
        if not self.steady(target) or any(isinstance(part.slice, ast.Slice) for part in parts):
            return
        loose = [names_of([p.slice], name.id) != [] or not self.reads.settled(p.slice) for p in parts]
        held = copied(target) if any(loose) else target
        keys = [part.slice for part, own in zip(subscripts_of(held), loose, strict=True) if own]
        self.found[span_of(name)] = Stored(s, held, keys, appended(s) is not None)

    def steady(self, target: ast.expr) -> bool:
        path = access_path(target)
        return isinstance(path[0], ast.Name) and not any(map(self.reads.runs, path))

    def keys_first(self, s: ast.stmt, name: ast.Name) -> list[ast.stmt]:
        made: list[ast.stmt] = []
        for part in subscripts_of(stored_into(s)):
            given = any(isinstance(n, ast.NamedExpr) for n in walk(part.slice))
            used = isinstance(s, ast.Assign) and not given and bool(names_of([part.slice], name.id))
            movable = self.reads.settled(part.slice) or self.reads.settled(part.value)
            if not isinstance(part.slice, ast.Slice) and movable and used:
                key = f"{KEY_LOCAL}{self.fresh()}"
                made.append(placed(ast.Assign([placed(ast.Name(key, ast.Store()), part.slice)], part.slice), s))
                part.slice = placed(ast.Name(key, ast.Load()), part.slice)
        return made
