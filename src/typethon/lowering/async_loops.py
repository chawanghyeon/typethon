import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.unpacking import assigned
from typethon.middle.program import ASYNC_SOURCE
from typethon.syntax.astutil import called, called_method, called_name, loaded, placed, replaced_in, source_text

Comp = ast.ListComp | ast.SetComp | ast.DictComp
IN_ORDER = (ast.Call, ast.keyword, ast.Attribute, ast.Subscript, ast.BinOp, ast.List, ast.Tuple, ast.Await)


def false(node: ast.AST) -> ast.expr:
    return placed(ast.Constant(False), node)


def is_async_comprehension(e: ast.AST | None) -> bool:
    return isinstance(e, Comp) and any(g.is_async for g in e.generators)


def empty_value(comp: Comp) -> ast.expr:
    if isinstance(comp, ast.ListComp):
        return placed(ast.List([], ast.Load()), comp)
    if isinstance(comp, ast.DictComp):
        return placed(ast.Dict([], []), comp)
    return called("set", [], comp)


def added(comp: Comp, name: str) -> ast.stmt:
    if isinstance(comp, ast.DictComp):
        slot = placed(ast.Subscript(loaded(name, comp), comp.key, ast.Store()), comp)
        return placed(ast.Assign([slot], comp.value), comp)
    adds = "append" if isinstance(comp, ast.ListComp) else "add"
    return placed(ast.Expr(called_method(loaded(name, comp), adds, [comp.elt], comp)), comp)


def comprehension_steps(comp: Comp, name: str) -> ast.stmt:
    inner = added(comp, name)
    for g in reversed(comp.generators):
        for test in reversed(g.ifs):
            inner = placed(ast.If(test, [inner], []), test)
        kind = ast.AsyncFor if g.is_async else ast.For
        inner = placed(kind(g.target, g.iter, [inner], []), comp)
    return inner


class Swapped(ast.NodeTransformer):
    def __init__(self, old: ast.expr, new: ast.expr) -> None:
        self.old, self.new = old, new

    def visit(self, node: ast.AST) -> ast.AST:
        return self.new if node is self.old else self.generic_visit(node)


def swapped(e: ast.expr | None, old: ast.expr, new: ast.expr) -> ast.expr:
    made = None if e is None else Swapped(old, new).visit(e)
    assert isinstance(made, ast.expr)
    return made


def plain(e: ast.AST) -> bool:
    return isinstance(e, ast.Name | ast.Constant) or (isinstance(e, ast.Attribute) and plain(e.value))


def first_evaluated(e: ast.AST) -> Comp | None:
    if isinstance(e, Comp) and is_async_comprehension(e):
        return e
    if not isinstance(e, IN_ORDER):
        return None
    parts = [part for part in ast.iter_child_nodes(e) if isinstance(part, ast.expr | ast.keyword)]
    first = next((part for part in parts if not plain(part)), None)
    return None if first is None else first_evaluated(first)


class AsyncLoops(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str]) -> None:
        self.fresh = fresh

    def visit_AsyncFor(self, node: ast.AsyncFor) -> list[ast.stmt]:
        self.generic_visit(node)
        if called_name(node.iter) == "range" or isinstance(node.iter, ast.List | ast.Tuple | ast.Set | ast.Dict):
            message = f"`{source_text(node.iter)}` waits for nothing, so `async for` does not take it"
            raise error_at(node.iter, Code.INVALID_LOOP, message, help_only("write a plain `for`"))
        held = node.iter if isinstance(node.iter, ast.Name) else None
        name = held.id if held is not None else f"{ASYNC_SOURCE}{self.fresh()}"
        more = f"$am{self.fresh()}"
        step = placed(ast.Call(loaded("anext", node), [loaded(name, node)], []), node)
        fetched = placed(ast.Assign([node.target], placed(ast.Await(step), node)), node)
        stop = placed(
            ast.ExceptHandler(loaded("StopAsyncIteration", node), None, [assigned(more, false(node), node)]), node
        )
        guarded = placed(ast.Try([fetched], [stop], node.body, []), node)
        loop = placed(ast.While(loaded(more, node), [guarded], node.orelse), node)
        setup = [assigned(more, placed(ast.Constant(True), node), node)]
        if held is not None:
            return [*setup, loop]
        done = placed(ast.Delete([placed(ast.Name(name, ast.Del()), node)]), node)
        return [assigned(name, node.iter, node), *setup, loop, done]

    def hoisted(self, node: ast.Assign | ast.AnnAssign | ast.Return | ast.Expr) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        out: list[ast.stmt] = []
        while (comp := None if node.value is None else first_evaluated(node.value)) is not None:
            name = f"$ac{self.fresh()}"
            steps = replaced_in([comprehension_steps(comp, name)], self)
            out += [assigned(name, empty_value(comp), comp), *steps]
            node.value = swapped(node.value, comp, loaded(name, comp))
        return [*out, node] if out else node

    visit_Assign = hoisted
    visit_AnnAssign = hoisted
    visit_Return = hoisted
    visit_Expr = hoisted


def lower_async_loops(func: ast.FunctionDef, fresh: Callable[[], str]) -> None:
    AsyncLoops(fresh).generic_visit(func)
    for n in ast.walk(func):
        if is_async_comprehension(n):
            raise error_at(
                n,
                Code.UNSUPPORTED_SYNTAX,
                "an async comprehension is the first thing its assignment, `return` or statement evaluates",
                help_only("write an `async for` loop that appends to the collection"),
            )
