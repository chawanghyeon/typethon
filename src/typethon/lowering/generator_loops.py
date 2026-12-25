import ast
from collections.abc import Callable

from typethon.lowering.closures import template
from typethon.lowering.iterables import YieldedLoops
from typethon.middle.program import LAMBDA, Taken
from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import Comprehension
from typethon.syntax.walk import Transformer


def is_plain(e: ast.expr) -> bool:
    return isinstance(e, ast.GeneratorExp) and not any(g.is_async for g in e.generators)


class GeneratorLoops(Transformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken]) -> None:
        self.fresh = fresh
        self.loops = YieldedLoops(fresh, taken)

    def visit_For(self, node: ast.For) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        source = node.iter
        if not isinstance(source, ast.GeneratorExp) or not is_plain(source):
            return node
        if len(source.generators) > 1:
            return self.stepped(node, source)
        loop = self.loops.apart(source).generators[0]
        body: list[ast.stmt] = [placed(ast.Assign([node.target], source.elt), node), *node.body]
        for test in reversed(loop.ifs):
            body = [placed(ast.If(test, body, []), test)]
        node.target, node.iter, node.body = loop.target, loop.iter, body
        return node

    def stepped(self, node: ast.For, source: ast.GeneratorExp) -> list[ast.stmt]:
        walker = template()
        walker.name, walker.body = f"{LAMBDA}{self.fresh()}", [self.loops.nested(source)]
        node.iter = placed(ast.Call(loaded(walker.name, source), [], []), source)
        return [placed(walker, source), node]

    def comprehension(self, node: Comprehension) -> ast.expr:
        self.generic_visit(node)
        node.generators = [part for g in node.generators for part in self.flat(g)]
        return node

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = comprehension

    def flat(self, g: ast.comprehension) -> list[ast.comprehension]:
        source = g.iter
        if not isinstance(source, ast.GeneratorExp) or not is_plain(source) or g.is_async:
            return [g]
        inner = self.loops.apart(source)
        single = placed(ast.List([inner.elt], ast.Load()), source)
        return [*inner.generators, ast.comprehension(g.target, single, g.ifs, 0)]
