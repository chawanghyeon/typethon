import ast
import copy
from collections.abc import Callable, Collection

from typethon.astutil import READ_BACK, is_method, names_of, placed
from typethon.errors import Span, span_of
from typethon.program import KEY_LOCAL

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
    if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Attribute | ast.Subscript):
        value = s.value
    else:
        value = None if call is None else call.args[0]
    return value if isinstance(value, ast.Name) else None


def stored_place(s: ast.stmt, at: ast.AST) -> ast.expr:
    if isinstance(s, ast.Assign):
        place = copy.deepcopy(s.targets[0])
        assert isinstance(place, ast.Attribute | ast.Subscript)
        place.ctx = ast.Load()
        return placed(place, at)
    call = appended(s)
    assert call is not None and isinstance(call.func, ast.Attribute)
    last = placed(ast.UnaryOp(ast.USub(), placed(ast.Constant(1), at)), at)
    return placed(ast.Subscript(copy.deepcopy(call.func.value), last, ast.Load()), at)


def rebinds(rest: list[ast.stmt], name: str) -> bool:
    if any(not isinstance(n.ctx, ast.Load) for n in names_of(rest, name)):
        return True
    return bool(names_of([n for s in rest for n in ast.walk(s) if isinstance(n, FUNCTIONS)], name))


class Stores:
    def __init__(self, fresh: Callable[[], str], reread: Collection[Span]) -> None:
        self.fresh = fresh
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
        if name is None or not isinstance(s, ast.Assign):
            return []
        made: list[ast.stmt] = []
        for part in subscripts_of(s.targets[0]):
            if not isinstance(part.slice, ast.Slice) and names_of([part.slice], name.id):
                key = f"{KEY_LOCAL}{self.fresh()}"
                made.append(placed(ast.Assign([placed(ast.Name(key, ast.Store()), part.slice)], part.slice), s))
                part.slice = placed(ast.Name(key, ast.Load()), part.slice)
        return made

    def read_again(self, s: ast.stmt, rest: list[ast.stmt]) -> list[ast.stmt]:
        name = stored_name(s)
        if name is None or span_of(name) not in self.reread or rebinds(rest, name.id):
            return []
        slot, target = f"{name.id}{self.fresh()}", placed(ast.Name(name.id, ast.Store()), name)
        for n in [target, *(n for n in names_of(rest, name.id) if "slot" not in vars(n))]:
            vars(n)["slot"] = slot
        again = placed(ast.Assign([target], stored_place(s, name)), s)
        vars(again)[READ_BACK] = True
        return [again]
