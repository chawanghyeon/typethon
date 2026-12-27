import ast
from collections.abc import Callable, Container
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.async_loops import false
from typethon.lowering.closures import template
from typethon.lowering.iterables import bound_names, loop_only, width
from typethon.lowering.map_calls import READS_ITEMS
from typethon.lowering.unpacking import MAPPED, ItemRewriter, Reads
from typethon.middle.function_names import LAMBDA
from typethon.middle.program import Taken, Taking, taken_from
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import starred
from typethon.syntax.expressions import is_none, named
from typethon.syntax.names import is_store, names_of, read_names
from typethon.syntax.new_nodes import assigning, loaded, store_name, whole, yielding_item
from typethon.syntax.scopes import own_parameters

READERS = (*READS_ITEMS, "enumerate", "zip")


def is_iter(e: ast.expr, count: int) -> TypeGuard[ast.Call]:
    plain = isinstance(e, ast.Call) and named(e.func, ("iter",)) and not e.keywords
    return plain and isinstance(e, ast.Call) and len(e.args) == count and not starred(e.args)


def unwrapped(e: ast.expr) -> ast.expr:
    return e.args[0] if is_iter(e, 1) else e


def stays_same(function: ast.expr, node: ast.For) -> None:
    for name in sorted(read_names(function)):
        stored = [n for n in names_of([node.target, *node.body], name) if is_store(n)]
        if stored:
            raise error_at(
                stored[0],
                Code.INVALID_ASSIGNMENT,
                f"`{name}` is read again for each item of this loop, so it is not assigned inside",
                help_only("assign the new value to another name"),
            )


class IterRewriter(ItemRewriter):
    def __init__(
        self, fresh: Callable[[], str], taken: dict[str, Taken], yielding: Container[str], reads: Reads
    ) -> None:
        super().__init__(fresh, taken, reads)
        self.yielding = yielding

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if named(node.func, READERS):
            node.args = [unwrapped(a) for a in node.args]
        return node

    def visit_comprehension(self, node: ast.comprehension) -> ast.comprehension:
        self.generic_visit(node)
        node.iter = unwrapped(node.iter)
        return node

    def visit_YieldFrom(self, node: ast.YieldFrom) -> ast.expr:
        self.generic_visit(node)
        node.value = unwrapped(node.value)
        return node

    def visit_For(self, node: ast.For) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        node.iter = unwrapped(node.iter)
        return self.polled(node, node.iter) if is_iter(node.iter, 2) else node

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        value = node.value
        if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
            return node
        if is_iter(value, 1) and self.makes_iterator(value.args[0]):
            node.value = value.args[0]
            return node
        if not is_iter(value, 1) and not is_iter(value, 2):
            return node
        out: list[ast.stmt] = []
        walker = template()
        walker.name, walker.body = f"{LAMBDA}{self.fresh()}", self.walked(value, out)
        node.value = placed(ast.Call(loaded(walker.name, value), [], []), value)
        return [*out, placed(walker, value), node]

    def makes_iterator(self, e: ast.expr) -> bool:
        if not isinstance(e, ast.Call):
            return False
        return named(e.func, self.yielding) or (isinstance(e.func, ast.Attribute) and e.func.attr in self.yielding)

    def walked(self, call: ast.Call, out: list[ast.stmt]) -> list[ast.stmt]:
        if len(call.args) == 2:
            call.args[1] = self.once(call.args[1], out)
            name = f"$v{self.fresh()}"
            loop = ast.For(store_name(name, call), call, [yielding_item(loaded(name, call), call)], [])
            return self.polled(placed(loop, call), call)
        by = taken_from(call, call.args[0], Taking.HANDS_OUT)
        source = self.kept(call.args[0], out)
        part, loads = bound_names(source, width(source), self.fresh, self.taken, by)
        return [placed(ast.For(part.target, source, [yielding_item(whole(loads, call), call)], []), call)]

    def once(self, e: ast.expr, out: list[ast.stmt]) -> ast.expr:
        if isinstance(e, ast.Constant):
            return e
        name = f"$h{self.fresh()}"
        out.append(assigning(name, e, e))
        return loaded(name, e)

    def kept(self, e: ast.expr, out: list[ast.stmt]) -> ast.expr:
        if isinstance(e, ast.Name | ast.Starred):
            return e
        if not isinstance(e, ast.Call) or not (loop_only(e) or named(e.func, MAPPED)):
            return self.once(e, out)
        if isinstance(e.func, ast.Attribute):
            e.func.value = self.kept(e.func.value, out)
        elif named(e.func, ("range",)):
            e.args = [self.once(a, out) for a in e.args]
        else:
            first = int(named(e.func, MAPPED))
            e.args[first:] = [self.kept(a, out) for a in e.args[first:]]
        return e

    def asked(self, node: ast.For, function: ast.expr) -> ast.expr:
        if isinstance(function, ast.Lambda) and not own_parameters(function.args):
            return function.body
        if not isinstance(function, ast.Name | ast.Attribute):
            raise error_at(
                function,
                Code.INVALID_ARGUMENT_TYPE,
                "`iter` with a last value takes a lambda without parameters, a function's name or a method",
                help_only("write `lambda: ...` around the call"),
            )
        if isinstance(function, ast.Attribute) and not self.reads.settled(function.value):
            raise error_at(
                function.value,
                Code.INVALID_ARGUMENT_TYPE,
                f"CPython works out `{source_text(function.value)}` once, before the first call of `{function.attr}`",
                help_only("keep the object in a variable first"),
            )
        stays_same(function, node)
        return placed(ast.Call(function, [], []), function)

    def polled(self, node: ast.For, call: ast.Call) -> list[ast.stmt]:
        function, sentinel = call.args
        out: list[ast.stmt] = []
        item, more = f"$n{self.fresh()}", f"$w{self.fresh()}"
        fetched = assigning(item, self.asked(node, function), function)
        last = self.once(sentinel, out)
        same = ast.Is() if is_none(last) else ast.Eq()
        test = placed(ast.Compare(loaded(item, function), [same], [last]), call)
        stop = placed(ast.If(test, [assigning(more, false(call), call), placed(ast.Continue(), call)], []), call)
        given = placed(ast.Assign([node.target], loaded(item, node.target)), node)
        loop = placed(ast.While(loaded(more, node), [fetched, stop, given, *node.body], node.orelse), node)
        return [*out, assigning(more, placed(ast.Constant(True), node), node), loop]
