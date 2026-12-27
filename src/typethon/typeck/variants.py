import ast
from collections.abc import Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.iterables import loop_only
from typethon.middle.function_names import inherited
from typethon.middle.library import Otherwise, Picked, Variant
from typethon.middle.program import DEFAULTED, UNSET, Func, FunctionValue, completion
from typethon.middle.types import JSONV, STR, ClassT, DynT, OptT, plain, present, show
from typethon.syntax.calls import called_name, keyword_values
from typethon.syntax.expressions import int_literal
from typethon.syntax.new_nodes import called
from typethon.typeck.method_calls import base_type, library_name
from typethon.typeck.method_values import plan_of
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import named_variable
from typethon.validate.class_shape import is_none


def is_made(cx: FnCtxt, callee: Func, k: ast.keyword) -> bool:
    want = present(next((p.type for p in callee.params if p.name == k.arg), None))
    if not isinstance(want, ClassT | DynT) or isinstance(k.value, ast.Tuple):
        return False
    got = present(base_type(cx, k.value))
    return isinstance(got, ClassT | DynT) and got != JSONV


def make_arguments(cx: FnCtxt, e: ast.Call, callee: Func, makers: Mapping[str, tuple[str, ...]]) -> None:
    for k in e.keywords:
        maker = makers.get(k.arg or "", ("",))[0]
        if not maker or is_none(k.value) or called_name(k.value) == maker:
            continue
        if not is_made(cx, callee, k):
            k.value = called(maker, [k.value], k.value)


def variant(cx: FnCtxt, e: ast.Call, callee: Func) -> Func:
    if e.lineno > 0:
        make_arguments(cx, e, callee, cx.libraries.makers_of(library_name(cx, callee)))
    for name, other in cx.libraries.variants_of(callee.name):
        if name in cx.funcs and picked(cx, e, other):
            e.args = [] if other.picked is Picked.NOTHING else e.args
            return cx.funcs[name]
    other = cx.libraries.otherwise_of(callee.name)
    if other is not None:
        require_named(cx, e.args[0], other)
    return defaulted(cx, e, callee)


def require_named(cx: FnCtxt, given: ast.expr, other: Otherwise) -> None:
    got = base_type(cx, given)
    if not isinstance(got, ClassT) or cx.errors.shown.get(got.name, got.name) not in other.takes:
        message = f"{other.wants}, got {show(got)}"
        raise error_at(given, Code.MISMATCHED_TYPES, message, help_only(other.advice))


def picked(cx: FnCtxt, e: ast.Call, other: Variant) -> bool:
    given = e.args[other.position] if len(e.args) > other.position else keyword_values(e).get(other.parameter)
    if other.picked is Picked.NOTHING:
        return len(e.args) <= 1 and not e.keywords and (given is None or int_literal(given) == 0)
    if given is None or other.picked is Picked.GIVEN:
        return given is not None
    if other.picked is Picked.TYPE and (is_none(given) or loop_only(given) or isinstance(given, ast.GeneratorExp)):
        return False
    if other.picked is Picked.TYPE:
        return plain(base_type(cx, given)) in other.takes
    return is_text(cx, given) if other.picked is Picked.TEXT else is_value(cx, given)


def is_text(cx: FnCtxt, e: ast.expr) -> bool:
    if isinstance(e, FunctionValue) or plan_of(cx, e) is not None:
        return False
    return present(base_type(cx, e)) == STR


def is_value(cx: FnCtxt, e: ast.expr) -> bool:
    var = named_variable(cx, e)
    return not is_none(e) and (var is None or not isinstance(var.type, OptT))


def defaulted(cx: FnCtxt, e: ast.Call, callee: Func) -> Func:
    given = e.args[1] if len(e.args) == 2 else keyword_values(e).get("default")
    if given is None or completion(callee.node) is None or callee.owner in cx.open_names:
        return callee
    kind = DEFAULTED if is_value(cx, given) else UNSET
    return cx.funcs.get(inherited(callee.name, kind), callee)
