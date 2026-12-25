import ast
from collections.abc import Callable

from typethon.lowering.generator_loops import is_plain, walked_by
from typethon.lowering.iter_calls import IterRewriter
from typethon.lowering.iterables import YieldedLoops
from typethon.lowering.lowered import Lowered, Scope
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import Transformer


class GeneratorValues(Transformer):
    def __init__(self, fresh: Callable[[], str], lowered: Lowered, scope: Scope) -> None:
        self.fresh = fresh
        self.iterators = IterRewriter(fresh, lowered.taken, scope.yielding, scope.reads)
        self.loops = YieldedLoops(fresh, lowered.taken)

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        source = node.value
        if not is_plain(source) or assigned_name(node) is None:
            return node
        out: list[ast.stmt] = []
        source.generators[0].iter = self.walked(source.generators[0].iter, out)
        walker, node.value = walked_by(self.fresh(), [self.loops.nested(source)], source)
        return [*out, walker, node]

    def walked(self, e: ast.expr, out: list[ast.stmt]) -> ast.expr:
        if not isinstance(e, ast.Call) or not self.iterators.makes_iterator(e):
            return self.iterators.kept(e, out)
        if isinstance(e.func, ast.Attribute):
            e.func.value = self.iterators.kept(e.func.value, out)
        e.args = [self.iterators.kept(a, out) for a in e.args]
        for keyword in e.keywords:
            keyword.value = self.iterators.kept(keyword.value, out)
        return e
