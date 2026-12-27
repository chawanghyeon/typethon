import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.decimal.type import DECIMAL
from typethon.middle.limits import Kept
from typethon.middle.natives import built, native_table
from typethon.middle.types import INT, NONE, STR, Prim
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.calls import called_name
from typethon.syntax.imports import taken_names
from typethon.syntax.new_nodes import called, called_method, loaded, part_of
from typethon.syntax.statements import after_imports, assigned_target
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import own_nodes

MODULE = "decimal"
DECIMAL_CONTEXT = "numbers/decimal_context.h"
HELD = Prim("decimal_context")
CONTEXT = "_decimal_Context"
MAX_PREC = 999999999999999999
ROUNDING = {
    "ROUND_HALF_EVEN": 0,
    "ROUND_HALF_UP": 1,
    "ROUND_HALF_DOWN": 2,
    "ROUND_DOWN": 3,
    "ROUND_UP": 4,
    "ROUND_CEILING": 5,
    "ROUND_FLOOR": 6,
    "ROUND_05UP": 7,
}
MAKERS = {
    "Context": "$decimal_context_of",
    "getcontext": "$decimal_getcontext",
    "localcontext": "$decimal_localcontext",
    "setcontext": "$decimal_setcontext",
}
SETTERS = {"prec": "$use_prec", "rounding": "$use_rounding"}
PROVIDED = (*MAKERS, "MAX_PREC")
NATIVES = native_table(
    {
        "decctx_new": ((INT, STR), HELD),
        "decctx_now": ((), HELD),
        "decctx_use": ((Kept(HELD),), NONE),
        "decctx_prec": ((HELD,), INT),
        "decctx_set_prec": ((HELD, INT), NONE),
        "decctx_rounding": ((HELD,), STR),
        "decctx_set_rounding": ((HELD, STR), NONE),
        "decctx_fixed": ((DECIMAL,), DECIMAL),
    },
    (DECIMAL_CONTEXT,),
)
UNTYPED = "typethon has the precision and the rounding of a context, not its {name}"
UNTYPED_ADVICE = "leave it out: the context has the value `decimal.DefaultContext` gives it"
WAITING = "the tasks of a program share one decimal context here, and CPython gives each task a context of its own"
WAITING_ADVICE = "work the numbers out before or after the wait, so nothing waits inside `with localcontext()`"

PAIR = "a: Decimal, b: Decimal"
OPERATIONS = {
    "abs": ("a: Decimal", "abs(a)"),
    "add": (PAIR, "a + b"),
    "create_decimal_from_float": ("f: float", "ttw__native_decctx_fixed(Decimal(f))"),
    "divide": (PAIR, "a / b"),
    "divide_int": (PAIR, "a // b"),
    "minus": ("a: Decimal", "-a"),
    "multiply": (PAIR, "a * b"),
    "normalize": ("a: Decimal", "a.normalize()"),
    "plus": ("a: Decimal", "+a"),
    "power": ("a: Decimal, b: int", "a ** b"),
    "quantize": (PAIR, "a.quantize(b)"),
    "remainder": (PAIR, "a % b"),
    "sqrt": ("a: Decimal", "a.sqrt()"),
    "subtract": (PAIR, "a - b"),
    "to_integral_value": ("a: Decimal", "a.to_integral_value()"),
}
OPERATION = """
    def {name}(self, {params}) -> Decimal:
        before = ttw__native_decctx_now()
        ttw__native_decctx_use(self.ttw__h)
        try:
            return {value}
        finally:
            ttw__native_decctx_use(before)
"""
HEADER = """
from decimal import Decimal
from typing import Self
from typethon import inout, own
"""
CLASS = """
class _decimal_Context:
    def __init__(self, *, ttw__h: own[ttw__decimal_context]) -> None:
        self.ttw__h: ttw__decimal_context = ttw__h

    @property
    def prec(self) -> int:
        return ttw__native_decctx_prec(self.ttw__h)

    @prec.setter
    def prec(self, value: int) -> None:
        ttw__native_decctx_set_prec(self.ttw__h, value)

    @property
    def rounding(self) -> str:
        return ttw__native_decctx_rounding(self.ttw__h)

    @rounding.setter
    def rounding(self, value: str) -> None:
        ttw__native_decctx_set_rounding(self.ttw__h, value)

    def ttw__use_prec(self, value: int) -> None:
        ttw__native_decctx_set_prec(self.ttw__h, value)

    def ttw__use_rounding(self, value: str) -> None:
        ttw__native_decctx_set_rounding(self.ttw__h, value)

    def copy(self) -> "_decimal_Context":
        return _decimal_Context(ttw__h=ttw__native_decctx_new(self.prec, self.rounding))

    def create_decimal(self, num: str | int | float | Decimal = "0") -> Decimal:
        before = ttw__native_decctx_now()
        ttw__native_decctx_use(self.ttw__h)
        try:
            if isinstance(num, str):
                exact = num == num.strip() and "_" not in num
                return ttw__native_decctx_fixed(Decimal(num if exact else ""))
            if isinstance(num, int):
                return ttw__native_decctx_fixed(Decimal(num))
            if isinstance(num, float):
                return ttw__native_decctx_fixed(Decimal(num))
            return ttw__native_decctx_fixed(num)
        finally:
            ttw__native_decctx_use(before)
"""
FUNCTIONS = """
class _decimal_Local:
    def __init__(self, made: _decimal_Context) -> None:
        self.ttw__made: _decimal_Context = made
        self.ttw__saved: _decimal_Context = made

    def __enter__(self: inout[Self]) -> _decimal_Context:
        self.ttw__saved = ttw__decimal_getcontext()
        ttw__native_decctx_use(self.ttw__made.ttw__h)
        return self.ttw__made

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        ttw__native_decctx_use(self.ttw__saved.ttw__h)


def ttw__decimal_getcontext() -> _decimal_Context:
    return _decimal_Context(ttw__h=ttw__native_decctx_now())


def ttw__decimal_setcontext(context: _decimal_Context) -> None:
    ttw__native_decctx_use(context.ttw__h)


def ttw__decimal_context_of(prec: int | None = None, rounding: str | None = None) -> _decimal_Context:
    made = _decimal_Context(ttw__h=ttw__native_decctx_new(28, "ROUND_HALF_EVEN"))
    if prec is not None:
        made.prec = prec
    if rounding is not None:
        made.rounding = rounding
    return made


def ttw__decimal_localcontext(
    ctx: _decimal_Context | None = None, *, prec: int | None = None, rounding: str | None = None
) -> _decimal_Local:
    made = ttw__decimal_getcontext().copy() if ctx is None else ctx.copy()
    if prec is not None:
        made.prec = prec
    if rounding is not None:
        made.rounding = rounding
    return _decimal_Local(made)
"""


def prelude() -> str:
    made = [OPERATION.format(name=name, params=params, value=value) for name, (params, value) in OPERATIONS.items()]
    return HEADER + CLASS + "".join(made) + FUNCTIONS


def waits(node: ast.With) -> ast.AST | None:
    inside = [n for stmt in node.body for n in (stmt, *own_nodes(stmt))]
    return next((n for n in inside if isinstance(n, ast.Await | ast.AsyncFor | ast.AsyncWith)), None)


class Contexts(Replaced):
    def __init__(self, names: set[str], errors: Diagnostics) -> None:
        constants = {name: ast.Constant(name) for name in ROUNDING} | {"MAX_PREC": ast.Constant(MAX_PREC)}
        makers = {name: ast.Name(made, ast.Load()) for name, made in MAKERS.items()}
        values: dict[str, ast.expr] = {**constants, **makers, "Context": ast.Name(CONTEXT, ast.Load())}
        super().__init__({name: value for name, value in values.items() if name in names})
        self.errors = errors
        self.used = bool(names & set(MAKERS))

    def maker(self, e: ast.expr) -> str | None:
        name = called_name(e)
        return name if name in MAKERS and name in self.values and not self.hides(name) else None

    def visit_Call(self, node: ast.Call) -> ast.expr:
        name = self.maker(node)
        self.generic_visit(node)
        if name is None:
            return node
        node.func = loaded(MAKERS[name], node.func)
        for kw in node.keywords if name in ("Context", "localcontext") else []:
            if kw.arg is not None and kw.arg not in (*SETTERS, "ctx"):
                self.errors.unsupported(kw.value, UNTYPED.format(name=f"`{kw.arg}`"), UNTYPED_ADVICE)
        return node

    def visit_With(self, node: ast.With) -> ast.With:
        local = any(self.maker(item.context_expr) == "localcontext" for item in node.items)
        waiting = waits(node) if local else None
        if waiting is not None:
            self.errors.unsupported(waiting, WAITING, WAITING_ADVICE)
        self.generic_visit(node)
        return node

    def set_now(self, target: ast.expr | None) -> ast.Attribute | None:
        if not isinstance(target, ast.Attribute) or target.attr not in SETTERS:
            return None
        return target if self.maker(target.value) == "getcontext" else None

    def stored(self, node: ast.stmt, target: ast.Attribute, value: ast.expr) -> ast.stmt:
        call = called_method(self.visit(target.value), SETTERS[target.attr], [self.visit(value)], node)
        return placed(ast.Expr(call), node)

    def visit_Assign(self, node: ast.Assign) -> ast.stmt:
        target = self.set_now(assigned_target(node))
        if target is not None:
            return self.stored(node, target, node.value)
        self.generic_visit(node)
        return node

    def visit_AugAssign(self, node: ast.AugAssign) -> ast.stmt:
        target = self.set_now(node.target)
        if target is not None:
            read = part_of(called("getcontext", [], target.value), target.attr, target)
            return self.stored(node, target, placed(ast.BinOp(read, node.op, node.value), node))
        self.generic_visit(node)
        return node


def lower_contexts(tree: ast.Module, errors: Diagnostics) -> None:
    names = taken_names(tree, (MODULE,), (*PROVIDED, *ROUNDING))
    if not names:
        return
    contexts = Contexts(names, errors)
    contexts.visit(tree)
    errors.settle(tree)
    if not contexts.used or not tree.body:
        return
    errors.shown |= {CONTEXT: "decimal.Context"}
    at = after_imports(tree.body)
    tree.body[at:at] = built(prelude(), anchor_of(tree.body[at:] or tree.body))
