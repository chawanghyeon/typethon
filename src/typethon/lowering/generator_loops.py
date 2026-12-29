import ast
from collections.abc import Callable, Container
from typing import TypeGuard

from typethon.lowering.closures import template
from typethon.lowering.iterables import YieldedLoops
from typethon.middle.function_names import LAMBDA
from typethon.middle.program import Taken
from typethon.syntax.astutil import placed
from typethon.syntax.calls import starred
from typethon.syntax.expressions import impure, named
from typethon.syntax.new_nodes import loaded, store_name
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


PAIRING = ("enumerate", "zip")
DISPLAYS = ("dict", "list", "set", "tuple")
Bound = list[tuple[ast.expr, ast.expr]]


def pairs_items(e: ast.expr) -> TypeGuard[ast.Call]:
    return isinstance(e, ast.Call) and named(e.func, PAIRING) and any(map(is_plain, e.args))


class GeneratorLoops(WalkerMaker):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken], shadowed: Container[str]) -> None:
        super().__init__(fresh, taken)
        self.shadowed = shadowed

    def opens(self, source: ast.expr, target: ast.expr) -> bool:
        if not pairs_items(source) or not isinstance(target, ast.Tuple) or starred(target.elts):
            return False
        assert isinstance(source.func, ast.Name)
        last, counts = len(source.args) - 1, source.func.id == "enumerate"
        fits = len(target.elts) == (2 if counts else len(source.args)) and source.func.id not in self.shadowed
        given = [(at, a) for at, a in enumerate(source.args) if is_plain(a)]
        return fits and all(
            len(a.generators) == 1 and not a.generators[0].ifs and (counts or at == last or not impure(a.elt))
            for at, a in given
        )

    def opened(self, source: ast.Call, target: ast.Tuple) -> Bound:
        first = int(named(source.func, ("enumerate",)))
        steps: Bound = []
        for at, a in enumerate(source.args):
            if not is_plain(a):
                continue
            inner = self.loops.apart(a)
            steps.append((target.elts[at + first], inner.elt))
            target.elts[at + first], source.args[at] = inner.generators[0].target, inner.generators[0].iter
        return steps

    def visit_Call(self, node: ast.Call) -> ast.expr:
        shown = isinstance(node.func, ast.Name) and node.func.id in DISPLAYS and node.func.id not in self.shadowed
        source = node.args[0] if shown and len(node.args) == 1 and not node.keywords else node
        if source is node or not pairs_items(source) or (named(node.func, ("dict",)) and len(source.args) != 2):
            self.generic_visit(node)
            return node
        count = 2 if named(source.func, ("enumerate",)) else len(source.args)
        names = [f"$z{self.fresh()}" for _ in range(count)]
        target = placed(ast.Tuple([store_name(name, source) for name in names], ast.Store()), source)
        if not self.opens(source, target):
            self.generic_visit(node)
            return node
        loads: list[ast.expr] = [loaded(name, source) for name in names]
        loop = ast.comprehension(target, source, [], 0)
        if named(node.func, ("dict",)):
            return self.comprehension(placed(ast.DictComp(loads[0], loads[1], [loop]), node))
        made = self.comprehension(placed(ast.ListComp(placed(ast.Tuple(loads, ast.Load()), source), [loop]), node))
        if named(node.func, ("list",)):
            return made
        node.args = [made]
        return node

    def visit_For(self, node: ast.For) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        source = node.iter
        if self.opens(source, node.target):
            assert isinstance(source, ast.Call) and isinstance(node.target, ast.Tuple)
            steps = self.opened(source, node.target)
            node.body = [*(placed(ast.Assign([target], value), node) for target, value in steps), *node.body]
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
        if self.opens(source, g.target) and not g.is_async:
            assert isinstance(source, ast.Call) and isinstance(g.target, ast.Tuple)
            single = [
                (target, placed(ast.List([value], ast.Load()), value))
                for target, value in self.opened(source, g.target)
            ]
            inner = [ast.comprehension(target, items, [], 0) for target, items in single]
            tests, g.ifs = g.ifs, []
            inner[-1].ifs = tests
            return [g, *inner]
        if not is_plain(source) or g.is_async:
            return [g]
        inner = self.loops.apart(source)
        single = placed(ast.List([inner.elt], ast.Load()), source)
        return [*inner.generators, ast.comprehension(g.target, single, g.ifs, 0)]
