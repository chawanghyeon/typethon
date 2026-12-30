import ast

from typethon.middle.types import ListT, TupleT, Type, repeated_item, show
from typethon.syntax.new_nodes import called
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.places import list_item, picks_item
from typethon.typeck.state import FnCtxt
from typethon.typeck.templates import Uses, define


def picked_item(cx: FnCtxt, e: ast.expr, base: Type) -> Type | None:
    item = repeated_item(base)
    if item is None or not isinstance(base, TupleT) or not isinstance(e, ast.Subscript) or not picks_item(e, base):
        return None
    list_item(cx, ListT(item), e.slice)
    size = len(base.elems)
    lines = [f"def pick(items: {show(base)}, i: int) -> {show(item)}:"]
    for k in range(size):
        lines += [f"    if i == {k} or i == {k - size}:", f"        return items[{k}]"]
    source = "\n".join([*lines, '    raise IndexError("tuple index out of range")', ""])
    name = define(Uses(cx, e), f"$picked({show(base)})", source, [])
    return rewritten_call(cx, e, called(name, [e.value, e.slice], e))
