import ast
from contextlib import suppress
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only, span_of, written_after
from typethon.middle.contracts import result_error, type_fix
from typethon.middle.program import Func, FunctionValue, Param
from typethon.middle.types import INFERRED, STR, DictT, FnT, Mode, Type, show
from typethon.syntax.contracts import contract_of
from typethon.syntax.expressions import string_literal
from typethon.syntax.rebinding import start, statement_at
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import walk
from typethon.typeck.annotations import resolve
from typethon.typeck.caller_evidence import Callers
from typethon.typeck.lineage import PENDING, pending
from typethon.typeck.param_evidence import one_of
from typethon.typeck.param_uses import guessed
from typethon.typeck.state import FnCtxt

UNTYPED = (
    "a lambda takes its parameter types from the `Callable[...]` it is assigned to or passed to, or from "
    "the `key` of sorted, list.sort, min and max"
)
TELL = help_only("annotate the variable or field `Callable[...]`, or define the function with `def`")


def table_of(cx: FnCtxt, e: FunctionValue) -> ast.Assign | ast.Return | None:
    s = statement_at(cx.errors.text_at(e), start(e))
    if not isinstance(s, ast.Assign | ast.Return) or (isinstance(s, ast.Assign) and assigned_name(s) is None):
        return None
    held = s.value.values if isinstance(s.value, ast.Dict) and None not in s.value.keys else []
    return s if any(isinstance(value, ast.Lambda) and start(value) == start(e) for value in held) else None


def keep_table(cx: FnCtxt, e: FunctionValue) -> bool:
    if table_of(cx, e) is None:
        return False
    cx.lambda_tables[span_of(e)] = e
    return True


def loose_functions(cx: FnCtxt) -> dict[str, Func]:
    loose = {name: held for name, held in cx.lifted.items() if name not in cx.funcs and held.node.lineno > 0}
    return {
        name: Func(name, [loose_parameter(cx, a) for a in held.node.args.args], INFERRED, held.node, lam=held.lam)
        for name, held in loose.items()
        if bool(cx.lambda_tables) or not held.lam
    }


def loose_parameter(cx: FnCtxt, a: ast.arg) -> Param:
    with suppress(CompileError):
        if a.annotation is not None:
            return Param(a.arg, resolve(cx, contract_of(a.annotation)[1]), Mode.READ)
    return Param(a.arg, PENDING, Mode.READ)


def merged(callers: Callers, held: list[tuple[Func, int]]) -> FnT | None:
    given = [[guessed(callers.cx, f, p) if pending(p) else p.type for p in f.params[kept:]] for f, kept in held]
    if len(set(map(len, given))) != 1:
        return None
    params = [one_of(list(column)) for column in zip(*given, strict=True)]
    ret = one_of([callers.of(f).result_of(f) for f, _ in held])
    known = tuple(t for t in params if t is not None)
    return FnT(known, ret) if ret is not None and len(known) == len(params) else None


def table_type(callers: Callers, table: ast.Dict) -> Type | None:
    texts = all(key is not None and string_literal(key) is not None for key in table.keys)
    values = [value for value in table.values if isinstance(value, FunctionValue) and value.func in callers.funcs]
    known = [(callers.funcs[value.func], len(value.captures)) for value in values]
    sig = merged(callers, known) if texts and len(known) == len(table.values) else None
    return None if sig is None else DictT(STR, sig)


def table_fix(callers: Callers, e: FunctionValue) -> Fix:
    cx, s = callers.cx, table_of(callers.cx, e)
    inside = ((f.func, n) for f in callers.shared.values() for n in walk(f.body))
    func, table = next(((f, n) for f, n in inside if isinstance(n, ast.Dict) and e in n.values), (None, None))
    t = None if table is None else table_type(callers, table)
    if t is None or s is None or func is None:
        return TELL
    if isinstance(s, ast.Return):
        return result_error(cx.errors, func, t).diagnostics[0].fix or TELL
    edit = written_after(s.targets[0], f": {show(t)}")
    return type_fix(cx.errors, replace(edit, span=replace(edit.span, file=span_of(e).file)), "the type of the table")


def report_tables(callers: Callers) -> None:
    for e in callers.cx.lambda_tables.values():
        callers.cx.errors.record(error_at(e, Code.LENT_FUNCTION, UNTYPED, table_fix(callers, e)))
