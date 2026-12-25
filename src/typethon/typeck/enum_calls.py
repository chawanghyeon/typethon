import ast

from typethon.middle.program import ClassTools
from typethon.middle.types import EnumT, NamedT, Type
from typethon.syntax.new_nodes import called, written_call
from typethon.typeck.arguments import called_instead, rewritten_call
from typethon.typeck.state import FnCtxt
from typethon.validate.class_shape import class_tools


def tools_of(cx: FnCtxt, t: Type) -> ClassTools:
    if isinstance(t, EnumT):
        return cx.enums[t.name].tools
    node = cx.record_nodes.get(t.name) if isinstance(t, NamedT) else None
    return ClassTools() if node is None else class_tools(node)


def lifted_property(cx: FnCtxt, e: ast.Attribute, base: EnumT | NamedT) -> Type | None:
    made = tools_of(cx, base).properties.get(e.attr)
    return None if made is None else rewritten_call(cx, e, called(made, [e.value], e))


def lifted_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: EnumT | NamedT) -> Type | None:
    made = tools_of(cx, recv).methods.get(f.attr)
    return None if made is None else called_instead(cx, e, cx.funcs[made], [f.value, *e.args], f"`{f.attr}`")


def lifted_text(cx: FnCtxt, a: ast.expr, t: Type) -> ast.Call | None:
    made = tools_of(cx, t).text
    return written_call(made, [a], a) if made else None
