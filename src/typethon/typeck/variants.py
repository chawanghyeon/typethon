import ast

from typethon.lowering.iterables import loop_only
from typethon.middle.library import Picked, Variant
from typethon.middle.program import DEFAULTED, UNSET, Func, FunctionValue, completion, inherited
from typethon.middle.types import STR, OptT, plain, present
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import int_literal
from typethon.typeck.method_calls import base_type
from typethon.typeck.method_values import plan_of
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import named_variable
from typethon.validate.class_shape import is_none


def variant(cx: FnCtxt, e: ast.Call, callee: Func) -> Func:
    owner, _, method = callee.name.rpartition(".")
    template, _, arguments = owner.partition("[")
    for other in cx.libraries.variants.get(f"{template}.{method}" if arguments else callee.name, ()):
        name = f"{owner}.{other.name.rpartition('.')[2]}" if arguments else other.name
        if name in cx.funcs and picked(cx, e, other):
            e.args = [] if other.picked is Picked.NOTHING else e.args
            return cx.funcs[name]
    return defaulted(cx, e, callee)


def picked(cx: FnCtxt, e: ast.Call, other: Variant) -> bool:
    given = e.args[other.position] if len(e.args) > other.position else keyword_values(e).get(other.parameter)
    if other.picked is Picked.NOTHING:
        return len(e.args) <= 1 and not e.keywords and (given is None or int_literal(given) == 0)
    if given is None:
        return False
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
