import ast
from functools import partial

from typethon.middle.program import Collect, Gather, Steps, Taking, taken_from
from typethon.middle.types import JSONV, ListT, Mode, Type, shared_items
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_place
from typethon.syntax.new_nodes import loaded, store_name
from typethon.typeck.displays import gathered, infer_List, lending_in
from typethon.typeck.method_calls import base_type
from typethon.typeck.operators import infer_BinOp
from typethon.typeck.places import is_variable_place
from typethon.typeck.state import FnCtxt


def joined_parts(e: ast.expr) -> list[ast.expr]:
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
        return [*joined_parts(e.left), *joined_parts(e.right)]
    if isinstance(e, ast.List):
        return e.elts
    return [placed(ast.Starred(e, ast.Load()), e)]


def whole_steps(part: ast.expr) -> bool:
    return isinstance(part, ast.Slice) and part.step is None


def lent_elem(cx: FnCtxt, part: ast.expr) -> Type | None:
    place = part.value if isinstance(part, ast.Starred) else part
    if part is not place and isinstance(place, ast.Subscript) and whole_steps(place.slice):
        place = place.value
    if not is_place(place) or not is_variable_place(cx, place):
        return None
    held = base_type(cx, place)
    if part is place:
        return held
    return held.elem if type(held) is ListT else None


def each_lent(cx: FnCtxt, name: str, part: ast.expr) -> tuple[ast.stmt, ast.expr]:
    if not isinstance(part, ast.Starred):
        return Collect(name, part, Gather.LIST, part), part
    item = f"$s{cx.fresh()}"
    cx.taken |= {item: taken_from(part, part.value, Taking.LISTS)}
    held = loaded(item, part)
    return placed(ast.For(store_name(item, part), part.value, [Collect(name, held, Gather.LIST, part)], []), part), held


def joined_lent(cx: FnCtxt, e: ast.BinOp | ast.List) -> Type | None:
    parts = joined_parts(e)
    if e not in cx.viewable or not any(isinstance(part, ast.Starred) for part in parts):
        return None
    elem = lent_elem(cx, parts[0])
    if elem is None or elem == JSONV or not shared_items(ListT(elem)):
        return None
    if any(lent_elem(cx, part) != elem for part in parts[1:]):
        return None
    name = f"$c{cx.fresh()}"
    steps = [each_lent(cx, name, part) for part in parts]
    held = [value for _, value in steps]
    cx.lent_places.update(held)
    body = Steps([step for step, _ in steps], e)
    return lending_in(cx, held, partial(gathered, cx, e, (name, body, Gather.LIST), elem))


def infer_joined(cx: FnCtxt, e: ast.BinOp, expected: Type | None, use: Mode) -> Type:
    return joined_lent(cx, e) or infer_BinOp(cx, e, expected, use)


def infer_listed(cx: FnCtxt, e: ast.List, expected: Type | None, use: Mode) -> Type:
    return joined_lent(cx, e) or infer_List(cx, e, expected, use)
