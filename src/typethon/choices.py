import ast
import copy
from collections.abc import Callable

from typethon.astutil import is_not, loaded, placed
from typethon.syntax import store_name
from typethon.unpacking import simple_root

Tested = ast.If | ast.While | ast.IfExp | ast.Assert


class ChoiceRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], getters: set[str]) -> None:
        self.fresh = fresh
        self.getters = getters

    def tested(self, test: ast.expr) -> ast.expr:
        if isinstance(test, ast.BoolOp):
            test.values = [self.tested(v) for v in test.values]
            return test
        if is_not(test):
            test.operand = self.tested(test.operand)
            return test
        return self.visit(test)

    def visit_test(self, node: Tested) -> Tested:
        test, node.test = self.tested(node.test), ast.Constant(True)
        self.generic_visit(node)
        node.test = test
        return node

    visit_If = visit_While = visit_IfExp = visit_Assert = visit_test

    def visit_comprehension(self, node: ast.comprehension) -> ast.comprehension:
        tests, node.ifs = [self.tested(test) for test in node.ifs], []
        self.generic_visit(node)
        node.ifs = tests
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        return self.tested(node) if isinstance(node.op, ast.Not) else self.inside(node)

    def inside(self, node: ast.expr) -> ast.expr:
        self.generic_visit(node)
        return node

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.op, ast.And) or all(map(is_test, node.values)):
            return node
        chosen = node.values[-1]
        for value in reversed(node.values[:-1]):
            chosen = placed(self.choice(value, chosen), node)
        return chosen

    def choice(self, value: ast.expr, other: ast.expr) -> ast.IfExp:
        if simple_root(value, self.getters) is not None:
            return ast.IfExp(value, copy.deepcopy(value), other)
        temp = f"$t{self.fresh()}"
        return ast.IfExp(placed(ast.NamedExpr(store_name(temp, value), value), value), loaded(temp, value), other)


def is_test(e: ast.expr) -> bool:
    if isinstance(e, ast.BoolOp):
        return all(map(is_test, e.values))
    return isinstance(e, ast.Compare) or is_not(e)
