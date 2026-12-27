import ast
from collections.abc import Callable

from typethon.lowering.generator_loops import WalkerMaker, is_plain
from typethon.lowering.iter_calls import IterRewriter
from typethon.lowering.lowered import Lowered, Scope
from typethon.syntax.statements import assigned_name


class GeneratorValues(WalkerMaker):
    def __init__(self, fresh: Callable[[], str], lowered: Lowered, scope: Scope) -> None:
        super().__init__(fresh, lowered.taken)
        self.iterators = IterRewriter(fresh, lowered.taken, scope.yielding, scope.reads)

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        source = node.value
        if not is_plain(source) or assigned_name(node) is None:
            return node
        out: list[ast.stmt] = []
        source.generators[0].iter = self.walked(source.generators[0].iter, out)
        walker, node.value = self.walked_by(source)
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
