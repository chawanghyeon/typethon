import ast

from typethon.middle.types import EnumT, Type
from typethon.syntax.new_nodes import called, written_call
from typethon.typeck.arguments import called_instead, rewritten_call
from typethon.typeck.state import FnCtxt


def enum_property(cx: FnCtxt, e: ast.Attribute, base: EnumT) -> Type | None:
    made = cx.enums[base.name].tools.properties.get(e.attr)
    return None if made is None else rewritten_call(cx, e, called(made, [e.value], e))


def enum_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: EnumT) -> Type | None:
    made = cx.enums[recv.name].tools.methods.get(f.attr)
    return None if made is None else called_instead(cx, e, cx.funcs[made], [f.value, *e.args], f"`{f.attr}`")


def enum_text(cx: FnCtxt, a: ast.expr, t: Type) -> ast.Call | None:
    made = cx.enums[t.name].tools.text if isinstance(t, EnumT) else ""
    return written_call(made, [a], a) if made else None
