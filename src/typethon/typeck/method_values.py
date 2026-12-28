import ast
from dataclasses import dataclass
from typing import Literal

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.lowering.closures import Lifted
from typethon.lowering.key_arguments import METHOD_OWNERS
from typethon.middle.function_names import LAMBDA, nested
from typethon.middle.program import FunctionValue
from typethon.middle.types import (
    BYTES,
    FLOAT,
    INT,
    STR,
    BoxFnT,
    ClassT,
    DictT,
    DynT,
    Kind,
    ListT,
    Mode,
    SetT,
    Type,
    immutable,
    present,
)
from typethon.syntax.astutil import order_of, placed, source_text
from typethon.syntax.expressions import dotted_name
from typethon.syntax.new_nodes import loaded, part_of
from typethon.syntax.walk import copied
from typethon.typeck.function_values import calling, infer_FunctionValue, signature_of
from typethon.typeck.instance_tests import read_as
from typethon.typeck.instances import settle_names
from typethon.typeck.lineage import getter_of, method_named
from typethon.typeck.narrowing import narrowed_type
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import names_function, visible
from typethon.validate.builtin_names import BUILTINS

RECEIVERS = (STR, BYTES, INT, FLOAT)
BORROWED = (Kind.READ, Kind.INOUT, Kind.CAPTURE, Kind.BORROW, Kind.LOOP, Kind.VIEW, Kind.GLOBAL)
Way = Literal["name", "bound", "unbound", "static"]


@dataclass(frozen=True)
class Plan:
    way: Way
    receiver: ast.Name | None = None


def unbound_needs_object(e: ast.Attribute) -> CompileError:
    return error_at(
        e,
        Code.INVALID_ARGUMENT_TYPE,
        f"`{source_text(e)}` takes the object as its first argument, so its `Callable[...]` needs a parameter for it",
    )


def function_from(cx: FnCtxt, e: ast.expr, expected: Type | None, use: Mode) -> Type | None:
    sig = signature_of(expected)
    if sig is None:
        return None
    if isinstance(e, ast.Name) and e in cx.defaulted and names_function(cx, e):
        value = cx.bound_values[e] = FunctionValue(e.id, [], e, e.id)
        return read_as(cx, value, infer_FunctionValue(cx, value, expected, Mode.READ))
    plan = plan_of(cx, e)
    if plan is None:
        return None
    check_receiver(cx, e, plan, expected)
    note_named(cx, e, plan, sig.params)
    apart = f"_{e.id}" if isinstance(e, ast.Name) and e in cx.defaulted else ""
    place = f"{order_of(e)[0]}_{e.lineno}_{e.col_offset}_{len(sig.params)}{apart}"
    name = nested(cx.current().name, f"{LAMBDA}${place}")
    captures: list[ast.expr] = [plan.receiver] if plan.receiver is not None else []
    if name not in cx.lifted:
        node = wrapper(e, plan, name, len(sig.params))
        cx.lifted[name] = Lifted(node, len(captures), True)
        settle_names(cx, node)
    value = FunctionValue(name, captures, e, source_text(e))
    t = infer_FunctionValue(cx, value, expected, Mode.READ)
    cx.bound_values[e] = value
    return read_as(cx, value, t)


def plan_of(cx: FnCtxt, e: ast.expr) -> Plan | None:
    if isinstance(e, ast.Name):
        return named_plan(cx, e)
    if not isinstance(e, ast.Attribute) or not isinstance(e.ctx, ast.Load):
        return None
    if of_library(cx, e):
        return Plan("static")
    return attribute_plan(cx, e, e.value) if isinstance(e.value, ast.Name) else None


def of_library(cx: FnCtxt, e: ast.Attribute) -> bool:
    path = dotted_name(e) or ""
    if path.partition(".")[0] in cx.current().vars:
        return False
    owner = cx.libraries.named(path.rpartition(".")[0], cx.module.brought)
    return cx.libraries.gives_function(path, cx.module.brought) or e.attr in cx.libraries.classes.get(owner, ())


def named_plan(cx: FnCtxt, e: ast.Name) -> Plan | None:
    if not isinstance(e.ctx, ast.Load) or e.id in cx.type_vars or e.id in cx.generic_classes:
        return None
    known = e.id in cx.classes or e.id in cx.enums or e.id in BUILTINS
    if not known and not cx.libraries.gives_function(e.id, cx.module.brought):
        return None
    return Plan("name") if visible(cx, e) is None else None


def attribute_plan(cx: FnCtxt, e: ast.Attribute, base: ast.Name) -> Plan | None:
    var = visible(cx, base)
    if var is None:
        return type_plan(cx, e, base)
    t = narrowed_type(cx, base, var.type)
    if isinstance(t, ClassT | DynT):
        found = t.name in cx.classes and e.attr not in cx.classes[t.name].fields
        found = found and getter_of(cx, e, t) is None and method_named(cx, t, e.attr) is not None
        return Plan("bound", base) if found else None
    if t in RECEIVERS or isinstance(t, ListT | DictT | SetT):
        return Plan("bound", base)
    return None


def type_plan(cx: FnCtxt, e: ast.Attribute, base: ast.Name) -> Plan | None:
    if base.id in METHOD_OWNERS:
        return Plan("unbound")
    if base.id not in cx.classes or base.id in cx.generic_classes or base.id in cx.type_vars:
        return None
    method = cx.funcs.get(f"{base.id}.{e.attr}")
    if method is None or method.decorator in ("property", "setter"):
        return None
    return Plan("static" if method.decorator == "staticmethod" else "unbound")


def check_receiver(cx: FnCtxt, e: ast.expr, plan: Plan, expected: Type | None) -> None:
    receiver = plan.receiver
    if receiver is None or not isinstance(present(expected), BoxFnT):
        return
    var = visible(cx, receiver)
    func = cx.current()
    own_self = func.receiver and bool(func.params) and func.params[0].name == receiver.id
    if var is not None and own_self and not immutable(var.type) and var.kind in BORROWED:
        raise error_at(
            e,
            Code.LENT_FUNCTION,
            f"`{source_text(e)}` would keep `{receiver.id}` for later, but `{shown_owner(func.name)}` only "
            "borrows it, and CPython shares the object",
            help_only(
                f"pass `{source_text(e)}` where a `Callable[...]` parameter takes it, or keep `Class.method` "
                f"and give it `{receiver.id}` when you call it"
            ),
        )


def note_named(cx: FnCtxt, e: ast.expr, plan: Plan, params: tuple[Type, ...]) -> None:
    if plan.way != "unbound" or not isinstance(e, ast.Attribute) or not isinstance(e.value, ast.Name) or not params:
        return
    taken = params[0]
    if e.value.id in cx.classes and isinstance(taken, ClassT | DynT):
        cx.named_methods.setdefault((e.value.id, e.attr, taken.name), e)


def wrapper(e: ast.expr, plan: Plan, name: str, arity: int) -> ast.FunctionDef:
    names = [f"$a{i}" for i in range(arity)]
    given = [loaded(n, e) for n in names]
    passed: list[ast.expr] = [*(given if plan.way != "unbound" else given[1:])]
    call = placed(ast.Call(callee(e, plan, given), passed, []), e)
    params = [*([plan.receiver.id] if plan.receiver is not None else []), *names]
    return calling(name, params, call, e)


def callee(e: ast.expr, plan: Plan, given: list[ast.Name]) -> ast.expr:
    if isinstance(e, ast.Name):
        return loaded(e.id, e)
    assert isinstance(e, ast.Attribute)
    if plan.way == "unbound" and not given:
        raise unbound_needs_object(e)
    return part_of(given[0] if plan.way == "unbound" else copied(e.value), e.attr, e)


def shown_owner(name: str) -> str:
    return name.rpartition(".<locals>.")[2] or name
