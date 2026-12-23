import ast

from typethon.middle.program import Func, FunctionValue
from typethon.middle.types import BoxFnT, ClassT, ClosureT, FnT, OptT
from typethon.syntax.astutil import keyword_values
from typethon.typeck.method_calls import base_type
from typethon.typeck.method_values import plan_of
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import named_variable
from typethon.validate.class_shape import is_none


def variant(cx: FnCtxt, e: ast.Call, callee: Func) -> Func:
    found = cx.libraries.variants.get(callee.name)
    if found is None:
        return callee
    given = e.args[found.position] if len(e.args) > found.position else keyword_values(e).get(found.parameter)
    if given is None or not (is_text(cx, given) if found.text else is_value(cx, given)):
        return callee
    return cx.funcs.get(found.name, callee)


def is_text(cx: FnCtxt, e: ast.expr) -> bool:
    if isinstance(e, FunctionValue) or plan_of(cx, e) is not None:
        return False
    return not isinstance(base_type(cx, e), ClassT | FnT | BoxFnT | ClosureT)


def is_value(cx: FnCtxt, e: ast.expr) -> bool:
    var = named_variable(cx, e)
    return not is_none(e) and (var is None or not isinstance(var.type, OptT))
