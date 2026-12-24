import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.program import Param, field_params
from typethon.middle.types import Type, show
from typethon.typeck.arguments import called_result
from typethon.typeck.generics import given_arguments, lent_argument
from typethon.typeck.instances import instance_named, instance_of, unify_type
from typethon.typeck.lineage import generic_in
from typethon.typeck.named_calls import call_named, new_object
from typethon.typeck.state import FnCtxt
from typethon.typeck.tables import annotated_as


def generic_called(cx: FnCtxt, e: ast.Call) -> str | None:
    f = e.func
    if isinstance(f, ast.Name) and f.id in cx.generic_classes and e not in cx.assembled:
        return f.id
    return None


def constructor_params(cx: FnCtxt, name: str) -> list[Param]:
    init = cx.funcs.get(f"{name}.__init__")
    if init is not None:
        return init.params
    return field_params(cx.classes[name])


def construct_generic(cx: FnCtxt, e: ast.Call, name: str, expected: Type | None) -> Type:
    wanted = instance_named(cx, name, expected, e)
    if wanted is not None:
        return call_named(cx, e, wanted)
    params = constructor_params(cx, name)
    given = given_arguments(cx, e, params, name)
    bound: dict[str, Type] = {}
    got = [inferred_argument(cx, a, p, bound) for a, p in zip(given, params, strict=True)]
    missing = [p for p in cx.generic_classes[name] if p not in bound]
    if missing:
        if expected is None:
            cx.unbound[e] = name, bound
        raise error_at(
            e,
            Code.INVALID_GENERIC,
            f"no argument says what `{missing[0]}` of `{name}` is",
            annotated_as(cx, e)
            or help_only(f"name the types, as `{name}[{', '.join(cx.generic_classes[name])}](...)`"),
        )
    inst = instance_of(cx, name, tuple(bound[p] for p in cx.generic_classes[name]), e).name
    for a, p, typed in zip(given, constructor_params(cx, inst), got, strict=True):
        t = lent_argument(cx, a, p.type, p) if typed is None else typed
        if t != p.type and cx.enter.coerce(cx, a, t, p.type, p.mode) != p.type:
            raise error_at(
                a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` of `{inst}` must be {show(p.type)}, got {show(t)}"
            )
    init = cx.funcs.get(f"{inst}.__init__")
    return called_result(cx, e, init) if init is not None else new_object(cx, e, inst)


def inferred_argument(cx: FnCtxt, a: ast.expr, p: Param, bound: dict[str, Type]) -> Type | None:
    if not generic_in(cx, p.type):
        return lent_argument(cx, a, p.type, p)
    if isinstance(a, ast.Constant) and a.value is None:
        return None
    got = lent_argument(cx, a, None, p)
    unify_type(cx, p.type, got, bound, a)
    return got
