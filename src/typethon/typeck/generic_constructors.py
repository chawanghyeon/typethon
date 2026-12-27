import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only
from typethon.middle.function_names import LOCALS
from typethon.middle.program import Func, Param, field_params
from typethon.middle.types import Type, show
from typethon.syntax.annotation_parts import type_names
from typethon.syntax.expressions import named
from typethon.syntax.walk import walk
from typethon.typeck.arguments import called_result
from typethon.typeck.generics import given_arguments, lent_argument
from typethon.typeck.instances import instance_named, instance_of, unify_type
from typethon.typeck.lineage import generic_in, template_of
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
        raise unsaid_type(e, name, missing[0], annotated_as(cx, e) or named_types(cx, name, ""))
    inst = instance_of(cx, name, tuple(bound[p] for p in cx.generic_classes[name]), e).name
    for a, p, typed in zip(given, constructor_params(cx, inst), got, strict=True):
        t = lent_argument(cx, a, p.type, p) if typed is None else typed
        if t != p.type and cx.enter.coerce(cx, a, t, p.type, p.mode) != p.type:
            raise error_at(
                a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` of `{inst}` must be {show(p.type)}, got {show(t)}"
            )
    init = cx.funcs.get(f"{inst}.__init__")
    return called_result(cx, e, init) if init is not None else new_object(cx, e, inst)


def unsaid_type(e: ast.Call, name: str, missing: str, fix: Fix) -> CompileError:
    return error_at(e, Code.INVALID_GENERIC, f"no argument says what `{missing}` of `{name}` is", fix)


def named_types(cx: FnCtxt, name: str, method: str) -> Fix:
    return help_only(f"name the types, as `{name}[{', '.join(cx.generic_classes[name])}]{method}(...)`")


def inferred_argument(cx: FnCtxt, a: ast.expr, p: Param, bound: dict[str, Type]) -> Type | None:
    if not generic_in(cx, p.type):
        return lent_argument(cx, a, p.type, p)
    if isinstance(a, ast.Constant) and a.value is None:
        return None
    got = lent_argument(cx, a, None, p)
    unify_type(cx, p.type, got, bound, a)
    return got


def static_copy(cx: FnCtxt, e: ast.Call, f: ast.Attribute, callee: Func) -> Func:
    name = callee.owner or ""
    if name not in cx.generic_classes or not named(f.value, (name,)) or not needs_types(cx, callee, set()):
        return callee
    wanted = instance_named(cx, name, cx.hints.get(e), e) if template_of(cx, callee.ret) == name else None
    copy = cx.funcs.get(f"{wanted or inferred_copy(cx, e, name, callee)}.{callee.name.removeprefix(f'{name}.')}")
    if copy is None:
        raise CompileError()
    return copy


def inferred_copy(cx: FnCtxt, e: ast.Call, name: str, callee: Func) -> str:
    bound: dict[str, Type] = {}
    if not callee.patterns:
        given = given_arguments(cx, e, callee.params, callee.name)
        for a, p in zip(given, callee.params, strict=True):
            if generic_in(cx, p.type):
                inferred_argument(cx, a, p, bound)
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
