import ast
from collections.abc import Callable, Collection

from typethon.diagnostics.errors import Span, span_of
from typethon.lowering.unpacking import Reads
from typethon.middle.program import KEY_LOCAL
from typethon.syntax.astutil import (
    READ_BACK,
    assigning,
    is_method,
    minus_one,
    names_of,
    placed,
    stores_part,
)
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


def stored_place(s: ast.stmt, at: ast.AST) -> ast.expr:
    place = copied(stored_into(s))
    if appended(s) is not None:
        return placed(ast.Subscript(place, minus_one(at), ast.Load()), at)
    assert isinstance(place, ast.Attribute | ast.Subscript)
    place.ctx = ast.Load()
    return placed(place, at)


def rebinds(rest: list[ast.stmt], name: str) -> bool:
    if any(not isinstance(n.ctx, ast.Load) for n in names_of(rest, name)):
        return True
    return bool(names_of([n for s in rest for n in walk(s) if isinstance(n, FUNCTIONS)], name))


class Stores:
    def __init__(self, fresh: Callable[[], str], reread: Collection[Span], reads: Reads) -> None:
        self.fresh = fresh
        self.reads = reads
        self.reread = reread

    def settle(self, body: list[ast.stmt]) -> None:
        settled: list[ast.stmt] = []
        for i, s in enumerate(body):
            for inner in bodies_of(s):
                self.settle(inner)
            settled += [*self.keys_first(s), s, *self.read_again(s, body[i + 1 :])]
        body[:] = settled

    def keys_first(self, s: ast.stmt) -> list[ast.stmt]:
        name = stored_name(s)
        if name is None:
            return []
        made: list[ast.stmt] = []
        again = span_of(name) in self.reread
        for part in subscripts_of(stored_into(s)):
            used = isinstance(s, ast.Assign) and bool(names_of([part.slice], name.id))
            settled = self.reads.settled(part.slice)
            movable = settled or self.reads.settled(part.value)
            if not isinstance(part.slice, ast.Slice) and movable and (used or (again and not settled)):
                key = f"{KEY_LOCAL}{self.fresh()}"
                made.append(placed(ast.Assign([placed(ast.Name(key, ast.Store()), part.slice)], part.slice), s))
                part.slice = placed(ast.Name(key, ast.Load()), part.slice)
        return made

    def read_again(self, s: ast.stmt, rest: list[ast.stmt]) -> list[ast.stmt]:
        name = stored_name(s)
        if name is None or span_of(name) not in self.reread or rebinds(rest, name.id):
            return []
        if not self.reads.settled(stored_into(s)):
            return []
        again = assigning(name.id, stored_place(s, name), name)
        slot, target = f"{name.id}{self.fresh()}", again.targets[0]
        for n in [target, *(n for n in names_of(rest, name.id) if "slot" not in vars(n))]:
            vars(n)["slot"] = slot
        placed(again, s)
        vars(again)[READ_BACK] = name
        return [again]
