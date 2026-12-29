import ast
from collections.abc import Callable

from typethon.lowering.generator_loops import WalkerMaker, is_plain, pairs_items
from typethon.lowering.iter_calls import IterRewriter
from typethon.lowering.lowered import Lowered, Scope
from typethon.syntax.expressions import impure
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

    def visit_For(self, node: ast.For) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        source = node.iter
        if not pairs_items(source):
            return node
        out: list[ast.stmt] = []
        last = max(at for at, a in enumerate(source.args) if is_plain(a))
        for at, a in enumerate(source.args[: last + 1]):
            if not is_plain(a):
                source.args[at] = self.iterators.kept(a, out) if impure(a) else a
                continue
            a.generators[0].iter = self.walked(a.generators[0].iter, out)
            walker, source.args[at] = self.walked_by(a)
            out.append(walker)
        return [*out, node]

    def walked(self, e: ast.expr, out: list[ast.stmt]) -> ast.expr:
        if not isinstance(e, ast.Call) or not self.iterators.makes_iterator(e):
            return self.iterators.kept(e, out)
        if isinstance(e.func, ast.Attribute):
            e.func.value = self.iterators.kept(e.func.value, out)
        e.args = [self.iterators.kept(a, out) for a in e.args]
        for keyword in e.keywords:
            keyword.value = self.iterators.kept(keyword.value, out)
        return e
