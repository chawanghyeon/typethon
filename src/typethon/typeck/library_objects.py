import ast

from typethon.middle.program import DictView, Func, Mode
from typethon.middle.types import ClassT, DictT, IterT, ListT, SetT, Type
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import dotted_name, is_place, named
from typethon.syntax.new_nodes import part_of
from typethon.syntax.statements import yielded
from typethon.typeck.narrowing import path_key
from typethon.typeck.places import variable_place
from typethon.typeck.state import FnCtxt


def iterated_field(node: ast.FunctionDef) -> str | None:
    loop = node.body[0] if len(node.body) == 1 else None
    if not isinstance(loop, ast.For) or loop.orelse or not isinstance(loop.target, ast.Name) or len(loop.body) != 1:
        return None
    given, held = yielded(loop.body[0]), loop.iter
    same = given is not None and named(given, (loop.target.id,))
    return held.attr if same and isinstance(held, ast.Attribute) and named(held.value, ("self",)) else None


def delegates(func: Func) -> bool:
    return func.name.endswith(".__iter__") and iterated_field(func.node) is not None


def walked_list(cx: FnCtxt, func: Func) -> str | None:
    name = iterated_field(func.node) if delegates(func) and func.owner in cx.classes else None
    held = None if name is None or func.owner is None else cx.classes[func.owner].fields.get(name)
    same = isinstance(held, ListT) and isinstance(func.ret, IterT) and func.ret.item == held.elem
    return name if same else None


def read_items(cx: FnCtxt, func: Func) -> Type | None:
    name = iterated_field(func.node) if delegates(func) else None
    held = None if name is None or func.owner not in cx.classes else cx.classes[func.owner].fields.get(name)
    if isinstance(held, ListT | SetT):
        return IterT(func.name, held.elem)
    return IterT(func.name, held.key) if isinstance(held, DictT) else None


def held_by_library(cx: FnCtxt, e: ast.expr) -> ast.expr:
    if isinstance(e, ast.Call) and dotted_name(e.func) == "copy.deepcopy" and len(e.args) == 1:
        e.args = [held_by_library(cx, e.args[0])]
        return e
    t = variable_place(cx, e) if is_place(e) else None
    return e if t is None else holding(cx, e, t)


def held_by_result(cx: FnCtxt, e: ast.expr) -> ast.expr:
    if not isinstance(e, ast.Call) or dotted_name(e.func) == "copy.deepcopy":
        return held_by_library(cx, e)
    return holding(cx, e, cx.enter.expr(cx, e, None, Mode.READ))


def holding(cx: FnCtxt, e: ast.expr, t: Type) -> ast.expr:
    made = cx.instances.get(t.name) if isinstance(t, ClassT) else None
    name = None if made is None else cx.libraries.contained.get(cx.errors.shown.get(made.template, ""))
    return e if name is None else part_of(e, name, e)


def held_items(cx: FnCtxt, e: ast.expr) -> ast.expr:
    held = held_by_library(cx, e)
    t = cx.types.get(e)
    func = cx.funcs.get(f"{t.name}.__iter__") if held is e and is_place(e) and isinstance(t, ClassT) else None
    name = None if func is None else iterated_field(func.node)
    return held if name is None else part_of(e, name, e)


def looping_keys(cx: FnCtxt, s: ast.For) -> tuple[str, str] | None:
    loop = cx.for_loops[s]
    target = s.target.elts[0] if isinstance(s.target, ast.Tuple) else s.target
    source, viewed = loop.source, method_call(loop.source)
    keyed = loop.view is DictView.KEYS if viewed is None else viewed[1].attr == "items"
    source = source if viewed is None else viewed[1].value
    path = path_key(cx, source) if keyed and is_place(source) else None
    return None if path is None or not isinstance(target, ast.Name) else (cx.bindings.key(target), path)


def keyed_by_loop(cx: FnCtxt, e: ast.Subscript) -> ast.expr:
    if e.slice in cx.keyed:
        return held_by_library(cx, e.value)
    if not cx.key_loops or not isinstance(e.slice, ast.Name) or not isinstance(e.ctx, ast.Load):
        return e.value
    held = held_by_library(cx, e.value)
    return held if (cx.bindings.key(e.slice), path_key(cx, held)) in cx.key_loops else e.value
