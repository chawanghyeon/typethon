import ast
from dataclasses import replace

from typethon.middle.natives import PREFIX
from typethon.middle.types import BOOL, Mode, OpaqueT, Type
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import access_path
from typethon.syntax.new_nodes import called, constants_at, loaded
from typethon.syntax.statements import caught_classes
from typethon.typeck.open_objects import is_open
from typethon.typeck.state import FnCtxt, written_as
from typethon.typeck.variables import visible


def open_step(cx: FnCtxt, e: ast.expr, step: str, base: Type, given: ast.Call) -> Type:
    assert isinstance(base, OpaqueT)
    given.func = loaded(f"{PREFIX}{base.rules.open}_{step}", e)
    return written_as(cx, e, given, None if e in cx.hinted else cx.hints.get(e))


def simple(e: ast.expr) -> bool:
    return isinstance(e, ast.Constant) or isinstance(access_path(e)[0], ast.Name)


def call_open(cx: FnCtxt, e: ast.Call, base: Type) -> Type:
    f = e.func
    if isinstance(f, ast.Attribute) and all(map(simple, [*e.args, *(k.value for k in e.keywords)])):
        args = [*constants_at([f.attr], f), f.value, *e.args]
        return open_step(cx, e, "method", base, placed(ast.Call(f, args, e.keywords), e))
    return open_step(cx, e, "call", base, placed(ast.Call(f, [f, *e.args], e.keywords), e))


def open_part(cx: FnCtxt, e: ast.Attribute | ast.Subscript, base: Type, expected: Type | None) -> Type:
    cx.hints[e] = expected
    if isinstance(e, ast.Subscript):
        return open_step(cx, e, "item", base, called("", [e.value, e.slice], e))
    return open_step(cx, e, "attribute", base, called("", [*constants_at([e.attr], e), e.value], e))


def open_operator(cx: FnCtxt, e: ast.expr, op: ast.AST, sides: list[ast.expr], types: list[Type]) -> Type | None:
    base = next(filter(is_open, types), None)
    return None if base is None else open_step(cx, e, type(op).__name__, base, called("", sides, e))


def leads_open(cx: FnCtxt, e: ast.expr) -> Type | None:
    if isinstance(e, ast.BinOp):
        return leads_open(cx, e.left) or leads_open(cx, e.right)
    if isinstance(e, ast.Attribute | ast.Subscript):
        return leads_open(cx, e.value)
    if isinstance(e, ast.Call):
        return leads_open(cx, e.func)
    held = visible(cx, e) if isinstance(e, ast.Name) else None
    return held.type if held is not None and is_open(held.type) else None


def open_compare(cx: FnCtxt, e: ast.Compare) -> Type | None:
    op, sides = e.ops[0], [e.left, e.comparators[0]]
    if isinstance(op, ast.In | ast.NotIn | ast.Is | ast.IsNot):
        cx.hints[e] = BOOL
    plain = {ast.NotIn: ast.In(), ast.IsNot: ast.Is()}.get(type(op), op)
    found = open_operator(cx, e, plain, sides, [t for side in sides if (t := leads_open(cx, side)) is not None])
    if found is not None and plain is not op:
        cx.rewrites[e] = replace(cx.rewrites[e], negate=True)
    return found


def opened_root(cx: FnCtxt, e: ast.expr) -> tuple[ast.expr, Type] | None:
    root, *steps = access_path(e)
    held = visible(cx, root) if isinstance(root, ast.Name) else None
    dotted = all(isinstance(step, ast.Attribute) for step in steps)
    return (root, held.type) if held is not None and is_open(held.type) and dotted else None


def classes_outside(cx: FnCtxt, handler: ast.ExceptHandler) -> list[ast.expr]:
    found = [(e, held) for e in caught_classes(handler) if (held := opened_root(cx, e)) is not None]
    if found:
        base = found[0][1][1]
        assert isinstance(base, OpaqueT)
        paths = [".".join(step.attr for step in access_path(e) if isinstance(step, ast.Attribute)) for e, _ in found]
        words = [ast.Constant(path) for path in paths]
        test = called(f"{PREFIX}{base.rules.open}_caught", [*words, *(root for _, (root, _) in found)], handler)
        cx.enter.expr(cx, test, None, Mode.READ)
        cx.guards[handler] = test
    return [e for e, _ in found]
