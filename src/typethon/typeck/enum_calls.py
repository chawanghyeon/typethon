import ast

from typethon.middle.program import ClassTools
from typethon.middle.types import EnumT, NamedT, Type
from typethon.syntax.new_nodes import called
from typethon.typeck.arguments import called_instead, rewritten_call
from typethon.typeck.method_calls import require_place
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
    tools, shown = tools_of(cx, recv), f"`{f.attr}`"
    if f.attr in tools.methods:
        return called_instead(cx, e, cx.funcs[tools.methods[f.attr]], [f.value, *e.args], shown)
    made = tools.statics.get(f.attr)
    if made is None:
        return None
    require_place(f, cx.funcs[made])
    return called_instead(cx, e, cx.funcs[made], e.args, shown)


def own_texts(cx: FnCtxt) -> dict[str, str]:
    tools = [(e.name, e.tools) for e in cx.enums.values()]
    tools += [(name, class_tools(node)) for name, node in cx.record_nodes.items()]
    return {name: found.text for name, found in tools if found.text}


def held_value(cx: FnCtxt, e: ast.expr, t: Type, wanted: Type | None = None) -> Type:
    if not isinstance(t, EnumT) or not cx.enums[t.name].mixin:
        return t
    value = cx.enums[t.name].value_type()
    if wanted not in (None, value):
        return t
    cx.value_reads[e] = value
    return value
