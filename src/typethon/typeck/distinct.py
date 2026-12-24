import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import QUALIFIER, Distinct
from typethon.middle.program import Func
from typethon.middle.types import NewT, Type, components
from typethon.syntax.new_nodes import called, loaded
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.state import FnCtxt


def distinct_of(cx: FnCtxt, t: Type) -> Distinct | None:
    return cx.libraries.distinct_named(t.label) if isinstance(t, NewT) else None


def named_here(cx: FnCtxt, t: Type) -> Type:
    kind = distinct_of(cx, t)
    if kind is None:
        return t
    label = next(name for name in cx.new_types if cx.libraries.distinct_named(name) is kind)
    return NewT(kind.base.name, label)


def distinct_function(cx: FnCtxt, t: Type, name: str) -> Func | None:
    assert isinstance(t, NewT)
    return cx.funcs.get(f"{t.label}{QUALIFIER}{name}")


def distinct_attribute(cx: FnCtxt, e: ast.Attribute, base: Type, kind: Distinct) -> Type | None:
    if not isinstance(e.ctx, ast.Load):
        return None
    callee = distinct_function(cx, base, e.attr) if e.attr in kind.properties else None
    if callee is None:
        raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"typethon's `{kind.name}` has no attribute `{e.attr}`")
    return rewritten_call(cx, e, called(callee.name, [e.value], e))


def distinct_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type, kind: Distinct) -> Type:
    name = f.attr
    if name in kind.properties:
        raise error_at(e, Code.INVALID_CALL, f"`{name}` is a property of a `{kind.name}`, read without `()`")
    callee = None if name in kind.hidden else distinct_function(cx, recv, name)
    if callee is None:
        message = kind.refused.get(name, f"typethon's `{kind.name}` has no method `{name}`")
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, message)
    e.func = loaded(callee.name, f)
    e.args = [f.value, *e.args]
    return cx.enter.invoke(cx, e, callee, callee.params, f"`{name}`")


def distinct_operator(cx: FnCtxt, e: ast.BinOp, left: Type) -> Type | None:
    kind = distinct_of(cx, left)
    name = None if kind is None else kind.operators.get(type(e.op))
    if name is None:
        return None
    callee = distinct_function(cx, left, name)
    assert callee is not None
    return rewritten_call(cx, e, called(callee.name, [e.left, e.right], e))


def distinct_comparison(cx: FnCtxt, left: Type, right: Type, e: ast.Compare) -> None:
    kinds = (distinct_of(cx, left), distinct_of(cx, right))
    kind = kinds[0] or kinds[1]
    if kind is None or None not in kinds or left != right or not kind.unequal:
        return
    message = f"a `{kind.name}` is never equal to a `{kind.base.name}` in CPython"
    raise error_at(e, Code.UNSUPPORTED_OPERATOR, message, help_only(kind.unequal))


def distinct_shown(cx: FnCtxt, t: Type, by_repr: bool) -> Distinct | None:
    kind = distinct_of(cx, t)
    if kind is not None:
        return kind if by_repr and kind.unshown is not None else None
    return next((found for c in components(t) if (found := distinct_shown(cx, c, True)) is not None), None)


def reject_distinct_repr(cx: FnCtxt, t: Type, node: ast.expr, code: Code, kind: str) -> None:
    found = distinct_shown(cx, t, kind == "repr")
    if found is not None and found.unshown is not None:
        message, advice = found.unshown
        raise error_at(node, code, message, help_only(advice))
