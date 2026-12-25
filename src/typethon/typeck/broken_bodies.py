import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, inside_library
from typethon.middle.contracts import CHANGED, KEEPS, contract_fix
from typethon.middle.program import Func, Param
from typethon.middle.types import (
    BoxFnT,
    ClassT,
    ClosureT,
    DictT,
    FnT,
    Kind,
    ListT,
    Mode,
    SetT,
    Type,
    immutable,
    is_copy,
    present,
)
from typethon.syntax.expressions import leaves
from typethon.syntax.walk import own_nodes
from typethon.typeck.state import FnCtxt


def given_back(node: ast.FunctionDef) -> set[ast.expr]:
    ends = [n for n in own_nodes(node) if isinstance(n, ast.Return | ast.Yield) and n.value is not None]
    return {leaf for n in ends if n.value is not None for leaf in leaves(n.value)}


def moves(cx: FnCtxt, t: Type) -> bool:
    if isinstance(t, ClassT) and t.name in cx.type_vars:
        return False
    return isinstance(t, ListT | DictT | SetT | ClassT) and not immutable(t) and not is_copy(t)


def kept_parameters(cx: FnCtxt, func: Func) -> dict[str, ast.expr]:
    given, found = given_back(func.node), dict[str, ast.expr]()
    for n in own_nodes(func.node):
        if not isinstance(n, ast.Name) or n in given or n in cx.json_calls:
            continue
        var = func.vars.get(cx.bindings.key(n))
        held = None if var is None else present(var.type) or var.type
        if var is None or held is None or var.kind is not Kind.READ or cx.uses.get(n) is not Mode.OWN:
            continue
        if cx.types.get(n) in (held, var.type) and moves(cx, held):
            found.setdefault(cx.bindings.key(n), n)
    return found


def lent_read_only(p: Param) -> bool:
    held = p.mode is Mode.READ and not p.captured and not isinstance(p.type, FnT | BoxFnT | ClosureT)
    return held and not immutable(p.type)


def lacking(func: Func, p: Param, kept: dict[str, ast.expr]) -> tuple[ast.expr, Mode, str] | None:
    receives = func.receiver and p is func.params[0]
    if p.name in kept and not (receives and p.name in func.changed):
        return kept[p.name], Mode.OWN, KEEPS
    return (func.changed[p.name], Mode.INOUT, CHANGED) if p.name in func.changed else None


def report_contracts(cx: FnCtxt, func: Func) -> None:
    if func.node not in cx.errors.broken or func.lam or inside_library(func.node) or func.node in cx.copies:
        return
    kept = kept_parameters(cx, func)
    for p in filter(lent_read_only, func.params):
        found = lacking(func, p, kept)
        if found is not None:
            place, mode, message = found
            with cx.errors.within():
                fix = contract_fix(cx, func.name, p, mode)
                raise error_at(place, Code.READONLY_PARAMETER, message.format(name=p.name), fix)
