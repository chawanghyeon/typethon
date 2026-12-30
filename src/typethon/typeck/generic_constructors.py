import ast
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only
from typethon.middle.function_names import LOCALS
from typethon.middle.program import Func, Param, field_params
from typethon.middle.types import DynT, Type, members_of, required_type, show
from typethon.syntax.annotation_parts import type_names
from typethon.syntax.calls import call_args, empty_display, empty_set
from typethon.syntax.contracts import written_contract
from typethon.syntax.declarations import annotated_fields
from typethon.syntax.expressions import named
from typethon.syntax.scopes import own_parameters
from typethon.syntax.walk import walk
from typethon.typeck.annotations import pair
from typethon.typeck.arguments import called_result, names_in, names_of
from typethon.typeck.filled_objects import filled_fix
from typethon.typeck.generics import (
    SIGNATURE,
    bind_result,
    callable_part,
    given_arguments,
    is_lambda,
    lent_argument,
    passed_as,
    unbound,
)
from typethon.typeck.instances import copy_wanted, instance_of, unify_type
from typethon.typeck.lineage import generic_in, seen_as, template_of
from typethon.typeck.named_calls import call_named, new_object
from typethon.typeck.refinements import Given, is_written, settle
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


def takes_protocol(cx: FnCtxt, t: Type | None) -> bool:
    members = [] if t is None else members_of(required_type(t))
    return any(isinstance(m, DynT) and m.name in cx.module.markers.protocols for m in members)


def construct_generic(cx: FnCtxt, e: ast.Call, name: str, expected: Type | None) -> Type:
    wanted = None if takes_protocol(cx, expected) else copy_wanted(cx, name, expected)
    if wanted is not None:
        return call_named(cx, e, wanted)
    params = constructor_params(cx, name)
    given = given_arguments(cx, e, params, name, names_in(cx, f"{name}.__init__", cx.classes[name].node))
    bound: dict[str, Type] = {}
    pairs = list(zip(given, params, strict=True))
    got = [None if left_open(cx, e, a) else inferred_argument(cx, a, p, bound) for a, p in pairs]
    typed = [(a, p, t) for a, p, t in zip(given, params, got, strict=True) if t is not None]
    flows = [Given(a, t, is_written(a), partial(unify_type, cx, p.type, based(cx, p, t), at=a)) for a, p, t in typed]
    settle(cx.types, flows, bound)
    bind_lambdas(cx, name, pairs, bound)
    missing = [p for p in cx.generic_classes[name] if p not in bound]
    if missing:
        if expected is None:
            cx.unbound[e] = name, bound
        fix = annotated_as(cx, e) or filled_fix(cx, e, name) or named_types(cx, name, "")
        raise unsaid_type(e, name, missing[0], fix)
    inst = instance_of(cx, name, tuple(bound[p] for p in cx.generic_classes[name]), e).name
    for a, p, held in zip(given, constructor_params(cx, inst), got, strict=True):
        t = lent_argument(cx, a, p.type, p) if held is None else passed_as(cx, a, held, p.type, p)
        if t != p.type:
            raise error_at(
                a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` of `{inst}` must be {show(p.type)}, got {show(t)}"
            )
    init = cx.funcs.get(f"{inst}.__init__")
    return called_result(cx, e, init) if init is not None else new_object(cx, e, inst)


def unsaid_type(e: ast.Call, name: str, missing: str, fix: Fix) -> CompileError:
    return error_at(e, Code.INVALID_GENERIC, f"no argument says what `{missing}` of `{name}` is", fix)


def named_types(cx: FnCtxt, name: str, method: str) -> Fix:
    return help_only(f"name the types, as `{name}[{', '.join(cx.generic_classes[name])}]{method}(...)`")


def based(cx: FnCtxt, p: Param, got: Type) -> Type:
    return seen_as(cx, got, template_of(cx, required_type(p.type)))


def left_open(cx: FnCtxt, e: ast.Call, a: ast.expr) -> bool:
    return is_lambda(cx, a) or left_empty(cx, e, a)


def left_empty(cx: FnCtxt, e: ast.Call, a: ast.expr) -> bool:
    if a in call_args(e):
        return False
    opened = isinstance(a, ast.Call) and generic_called(cx, a) is not None and not call_args(a)
    return opened or empty_display(a) or empty_set(a)


def inferred_argument(cx: FnCtxt, a: ast.expr, p: Param, bound: dict[str, Type]) -> Type | None:
    if not generic_in(cx, p.type):
        return lent_argument(cx, a, p.type, p)
    if isinstance(a, ast.Constant) and a.value is None:
        return None
    got = lent_argument(cx, a, None, p)
    unify_type(cx, p.type, based(cx, p, got), bound, a)
    return got


def bind_lambdas(cx: FnCtxt, name: str, given: list[tuple[ast.expr, Param]], bound: dict[str, Type]) -> None:
    written = written_types(cx, name)
    for a, p in given:
        known = is_lambda(cx, a) and p.name in written
        pattern = callable_part(written_contract(written[p.name])[1]) if known else None
        taken = None if pattern is None else pair(pattern, SIGNATURE)[0]
        if pattern is not None and taken is not None and not unbound(cx, taken, bound):
            bind_result(cx, a, pattern, bound)


def written_types(cx: FnCtxt, name: str) -> dict[str, ast.expr]:
    func = cx.funcs.get(name) or cx.funcs.get(f"{name}.__init__")
    if func is None:
        return {
            f.target.id: f.annotation for f in annotated_fields(cx.classes[name].node) if isinstance(f.target, ast.Name)
        }
    return {arg.arg: arg.annotation for arg in own_parameters(func.node.args) if arg.annotation is not None}


def static_copy(cx: FnCtxt, e: ast.Call, f: ast.Attribute, callee: Func) -> Func:
    name = callee.owner or ""
    if name not in cx.generic_classes or not named(f.value, (name,)) or not needs_types(cx, callee, set()):
        return callee
    wanted = copy_wanted(cx, name, cx.hints.get(e)) if template_of(cx, callee.ret) == name else None
    copy = cx.funcs.get(f"{wanted or inferred_copy(cx, e, name, callee)}.{callee.name.removeprefix(f'{name}.')}")
    if copy is None:
        raise CompileError()
    return copy


def inferred_copy(cx: FnCtxt, e: ast.Call, name: str, callee: Func) -> str:
    bound: dict[str, Type] = {}
    if not callee.patterns:
        given = given_arguments(cx, e, callee.params, callee.name, names_of(cx, callee))
        for a, p in zip(given, callee.params, strict=True):
            if generic_in(cx, p.type) and not is_lambda(cx, a):
                inferred_argument(cx, a, p, bound)
        bind_lambdas(cx, callee.name, list(zip(given, callee.params, strict=True)), bound)
    outer = cx.funcs.get(cx.current().name.split(LOCALS)[0]) or cx.current()
    around = cx.instances.get(outer.owner or "")
    if around is not None and around.template == name:
        bound = dict(zip(cx.generic_classes[name], around.args, strict=True)) | bound
    missing = [p for p in cx.generic_classes[name] if p not in bound]
    if missing:
        raise unsaid_type(e, name, missing[0], named_types(cx, name, callee.name.removeprefix(name)))
    return instance_of(cx, name, tuple(bound[p] for p in cx.generic_classes[name]), e).name


def needs_types(cx: FnCtxt, func: Func, seen: set[str]) -> bool:
    owner = func.owner or ""
    params = set(cx.generic_classes[owner])
    inner = [held.node for name, held in cx.lifted.items() if name.startswith(func.name + LOCALS)]
    nodes = [n for node in (func.node, *inner) for n in walk(node)]
    written = [n.annotation for n in nodes if isinstance(n, ast.arg | ast.AnnAssign)]
    named_here = {n.id for n in nodes if isinstance(n, ast.Name)}.union(*map(type_names, [*written, func.node.returns]))
    if params & named_here or template_of(cx, func.ret) == owner:
        return True
    seen.add(func.name)
    called = [n.attr for n in nodes if isinstance(n, ast.Attribute) and named(n.value, (owner,))]
    held = [cx.funcs[f"{owner}.{attr}"] for attr in called if f"{owner}.{attr}" in cx.funcs]
    return any(needs_types(cx, f, seen) for f in held if f.name not in seen and not f.receiver)
