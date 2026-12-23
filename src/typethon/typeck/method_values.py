import ast
from dataclasses import dataclass
from typing import Literal

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.lowering.closures import Lifted, template
from typethon.lowering.key_arguments import METHOD_OWNERS
from typethon.middle.program import LAMBDA, FunctionValue, nested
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
from typethon.resolve.resolve import resolve_scopes
from typethon.syntax.astutil import loaded, order_of, part_of, placed, source_text
from typethon.syntax.walk import copied
from typethon.typeck.function_values import FunctionValues, signature_of
from typethon.validate.syntax import BUILTINS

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


class MethodValues(FunctionValues):
    bound_values: dict[ast.expr, FunctionValue]
    free: dict[ast.FunctionDef, list[ast.Name]]

    def function_from(self, e: ast.expr, expected: Type | None, use: Mode) -> Type | None:
        sig = signature_of(expected)
        if sig is None:
            return None
        plan = self.plan_of(e)
        if plan is None:
            return None
        self.check_receiver(e, plan, expected)
        name = nested(self.current().name, f"{LAMBDA}${order_of(e)[0]}_{e.lineno}_{e.col_offset}_{len(sig.params)}")
        captures: list[ast.expr] = [plan.receiver] if plan.receiver is not None else []
        if name not in self.lifted:
            node = self.wrapper(e, plan, name, len(sig.params))
            self.lifted[name] = Lifted(node, len(captures), True)
            self.settle_names(node)
        value = FunctionValue(name, captures, e, source_text(e))
        t = self.infer_FunctionValue(value, expected, Mode.READ)
        self.bound_values[e] = value
        return self.read_as(value, t)

    def settle_names(self, node: ast.FunctionDef) -> None:
        self.free[node] = resolve_scopes(node, self.fresh, self.bindings)

    def plan_of(self, e: ast.expr) -> Plan | None:
        if isinstance(e, ast.Name):
            return self.named_plan(e)
        if isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load) and isinstance(e.value, ast.Name):
            return self.attribute_plan(e, e.value)
        return None

    def named_plan(self, e: ast.Name) -> Plan | None:
        if not isinstance(e.ctx, ast.Load) or e.id in self.type_vars or e.id in self.generic_classes:
            return None
        if e.id not in self.classes and e.id not in self.enums and e.id not in BUILTINS:
            return None
        return Plan("name") if self.visible(e) is None else None

    def attribute_plan(self, e: ast.Attribute, base: ast.Name) -> Plan | None:
        var = self.visible(base)
        if var is None:
            return self.type_plan(e, base)
        t = self.narrowed_type(base, var.type)
        if isinstance(t, ClassT | DynT):
            found = t.name in self.classes and e.attr not in self.classes[t.name].fields
            found = found and self.getter(e, t) is None and self.method_of(t, e.attr) is not None
            return Plan("bound", base) if found else None
        if t in RECEIVERS or isinstance(t, ListT | DictT | SetT):
            return Plan("bound", base)
        return None

    def type_plan(self, e: ast.Attribute, base: ast.Name) -> Plan | None:
        if base.id in METHOD_OWNERS:
            return Plan("unbound")
        if base.id not in self.classes or base.id in self.generic_classes or base.id in self.type_vars:
            return None
        method = self.funcs.get(f"{base.id}.{e.attr}")
        if method is None or method.decorator in ("property", "setter"):
            return None
        return Plan("static" if method.decorator == "staticmethod" else "unbound")

    def check_receiver(self, e: ast.expr, plan: Plan, expected: Type | None) -> None:
        receiver = plan.receiver
        if receiver is None or not isinstance(present(expected), BoxFnT):
            return
        var = self.visible(receiver)
        func = self.current()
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

    def wrapper(self, e: ast.expr, plan: Plan, name: str, arity: int) -> ast.FunctionDef:
        names = [f"$a{i}" for i in range(arity)]
        given = [loaded(n, e) for n in names]
        passed: list[ast.expr] = [*(given if plan.way != "unbound" else given[1:])]
        call = placed(ast.Call(self.callee(e, plan, given), passed, []), e)
        node = template()
        params = [*([plan.receiver.id] if plan.receiver is not None else []), *names]
        node.name = name
        node.args = ast.arguments(
            posonlyargs=[],
            args=[placed(ast.arg(p), e) for p in params],
            vararg=None,
            kwonlyargs=[],
            kw_defaults=[],
            kwarg=None,
            defaults=[],
        )
        node.body = [placed(ast.Return(call), e)]
        return placed(node, e)

    def callee(self, e: ast.expr, plan: Plan, given: list[ast.Name]) -> ast.expr:
        if isinstance(e, ast.Name):
            return loaded(e.id, e)
        assert isinstance(e, ast.Attribute)
        if plan.way == "unbound" and not given:
            raise unbound_needs_object(e)
        return part_of(given[0] if plan.way == "unbound" else copied(e.value), e.attr, e)


def shown_owner(name: str) -> str:
    return name.rpartition(".<locals>.")[2] or name
