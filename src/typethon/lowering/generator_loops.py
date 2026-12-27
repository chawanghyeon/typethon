import ast
from collections.abc import Callable
from typing import TypeGuard

from typethon.lowering.closures import template
from typethon.lowering.iterables import YieldedLoops
from typethon.middle.function_names import LAMBDA
from typethon.middle.program import Taken
from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import Comprehension
from typethon.syntax.walk import Transformer, walk


def awaits(e: ast.GeneratorExp) -> bool:
    first = {*walk(e.generators[0].iter)}
    return any(isinstance(n, ast.Await) and n not in first for n in walk(e))


def is_plain(e: ast.expr) -> TypeGuard[ast.GeneratorExp]:
    return isinstance(e, ast.GeneratorExp) and not any(g.is_async for g in e.generators) and not awaits(e)


def walked_by(name: str, body: list[ast.stmt], at: ast.expr) -> tuple[ast.stmt, ast.expr]:
    walker = template()
    walker.name, walker.body = f"{LAMBDA}{name}", body
    return placed(walker, at), placed(ast.Call(loaded(walker.name, at), [], []), at)


class GeneratorLoops(Transformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken]) -> None:
        self.fresh = fresh
        self.loops = YieldedLoops(fresh, taken)

    def visit_For(self, node: ast.For) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        source = node.iter
        if not is_plain(source):
            return node
        if len(source.generators) > 1:
            walker, node.iter = walked_by(self.fresh(), [self.loops.nested(source)], source)
            return [walker, node]
        loop = self.loops.apart(source).generators[0]
        body: list[ast.stmt] = [placed(ast.Assign([node.target], source.elt), node), *node.body]
        for test in reversed(loop.ifs):
            body = [placed(ast.If(test, body, []), test)]
        node.target, node.iter, node.body = loop.target, loop.iter, body
        return node

    def comprehension(self, node: Comprehension) -> ast.expr:
        self.generic_visit(node)
        node.generators = [part for g in node.generators for part in self.flat(g)]
        return node

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = comprehension

    def flat(self, g: ast.comprehension) -> list[ast.comprehension]:
        source = g.iter
        if not is_plain(source) or g.is_async:
            return [g]
        inner = self.loops.apart(source)
        single = placed(ast.List([inner.elt], ast.Load()), source)
        return [*inner.generators, ast.comprehension(g.target, single, g.ifs, 0)]
