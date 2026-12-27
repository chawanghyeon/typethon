import ast
from collections.abc import Callable
from typing import TypeGuard

from typethon.lowering.closures import template
from typethon.lowering.iterables import YieldedLoops
from typethon.middle.function_names import LAMBDA
from typethon.middle.program import Taken
from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import Comprehension, scope_table
from typethon.syntax.walk import Transformer, walk


def awaits(e: ast.GeneratorExp) -> bool:
    first = {*walk(e.generators[0].iter)}
    return any(isinstance(n, ast.Await) and n not in first for n in walk(e))


def is_plain(e: ast.expr) -> TypeGuard[ast.GeneratorExp]:
    return isinstance(e, ast.GeneratorExp) and not any(g.is_async for g in e.generators) and not awaits(e)


def rebound(e: ast.GeneratorExp, function: ast.FunctionDef) -> list[str]:
    inside = {*walk(e)}
    if not any(isinstance(n, ast.NamedExpr) for n in inside):
        return []
    scope = scope_table(function)
    generators = {n for g in walk(function) if isinstance(g, ast.GeneratorExp) for n in walk(g)}
    given = [(name, sites) for name, sites in scope.sites.items() if any(n in inside for n in sites)]
    around = {name for name, sites in given if any(n not in generators for n in sites)}
    return sorted(around | {n.id for n in scope.rebinds if n in inside})


class WalkerMaker(Transformer):
    function: ast.FunctionDef

    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken]) -> None:
        self.fresh = fresh
        self.loops = YieldedLoops(fresh, taken)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        around = vars(self).get("function", node)
        self.function = node
        self.generic_visit(node)
        self.function = around
        return node

    def walked_by(self, source: ast.GeneratorExp) -> tuple[ast.stmt, ast.expr]:
        names = rebound(source, self.function)
        walker = template()
        walker.name, walker.body = f"{LAMBDA}{self.fresh()}", [self.loops.nested(source)]
        if names:
            walker.body.insert(0, placed(ast.Nonlocal(names), source))
        return placed(walker, source), placed(ast.Call(loaded(walker.name, source), [], []), source)


class GeneratorLoops(WalkerMaker):
    def visit_For(self, node: ast.For) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        source = node.iter
        if not is_plain(source):
            return node
        if len(source.generators) > 1:
            walker, node.iter = self.walked_by(source)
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
