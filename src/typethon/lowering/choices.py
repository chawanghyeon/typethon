import ast
from collections.abc import Callable
from typing import TypeVar

from typethon.lowering.unpacking import Reads
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, starred
from typethon.syntax.expressions import int_literal, is_not
from typethon.syntax.new_nodes import called, conjunction, loaded, store_name
from typethon.syntax.walk import Transformer, copied, walk

CHOSEN = "$t"
N = TypeVar("N", bound=ast.AST)
BOOL_CALLS = {"all", "any", "bool", "callable", "isinstance"}
Tested = ast.If | ast.While | ast.IfExp | ast.Assert


class ChoiceRewriter(Transformer):
    def __init__(self, fresh: Callable[[], str], reads: Reads) -> None:
        self.fresh = fresh
        self.reads = reads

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

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        branches = as_branches(node.value)
        return self.inside(node) if branches is None else self.visit(branches)

    def visit_comprehension(self, node: ast.comprehension) -> ast.comprehension:
        tests, node.ifs = [self.tested(test) for test in node.ifs], []
        self.generic_visit(node)
        node.ifs = tests
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        return self.tested(node) if isinstance(node.op, ast.Not) else self.inside(node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        chosen = node.value
        first = isinstance(chosen, ast.IfExp) and isinstance(node.ctx, ast.Load) and int_literal(node.slice) == 0
        if not first or not isinstance(chosen, ast.IfExp) or not isinstance(chosen.orelse, ast.List):
            return node
        if len(chosen.orelse.elts) != 1 or not isinstance(chosen.orelse.elts[0], ast.Constant):
            return node
        body = placed(ast.Subscript(chosen.body, node.slice, ast.Load()), node)
        return placed(ast.IfExp(chosen.test, body, chosen.orelse.elts[0]), node)

    def inside(self, node: N) -> N:
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if isinstance(node.func, ast.IfExp):
            return self.visit(placed(called_by_choice(node, node.func), node))
        made = tested_items(node)
        if made is not None:
            made.elt = called("bool", [made.elt], made.elt)
        if called_name(node) != "bool" or len(node.args) != 1 or not isinstance(node.args[0], ast.BoolOp):
            return self.inside(node)
        return self.visit(placed(ast.IfExp(node.args[0], ast.Constant(True), ast.Constant(False)), node))

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.expr:
        if isinstance(node.op, ast.And):
            self.generic_visit(node)
            return self.last_of(node)
        chosen = self.visit(node.values[-1])
        others = [self.either(value) for value in node.values[:-1]]
        if is_test(chosen) and all(map(is_test, others)):
            node.values = [*others, chosen]
            return node
        for value in reversed(others):
            if isinstance(value, ast.BoolOp) and not is_test(value):
                made = self.picked(value, chosen)
            else:
                made = self.first_of(value, chosen)
            chosen = placed(made, node)
        return chosen

    def either(self, value: ast.expr) -> ast.expr:
        if not isinstance(value, ast.BoolOp) or isinstance(value.op, ast.Or):
            return self.visit(value)
        value.values = [*(self.tested(v) for v in value.values[:-1]), self.visit(value.values[-1])]
        return value

    def picked(self, value: ast.expr, other: ast.expr) -> ast.expr:
        assert isinstance(value, ast.BoolOp)
        *tests, last = value.values
        made = self.first_of(last, other)
        if isinstance(other, ast.Constant) or self.reads.repeatable(other):
            return ast.IfExp(conjunction(tests, value), placed(made, value), copied(other))
        if made is other:
            return self.first_of(self.last_of(value), other)
        if not isinstance(made, ast.IfExp):
            return ast.IfExp(conjunction(tests, value), made, other)
        return ast.IfExp(conjunction([*tests, made.test], value), made.body, other)

    def first_of(self, value: ast.expr, other: ast.expr) -> ast.expr:
        if isinstance(value, ast.Constant):
            return value if value.value else other
        held = display_items(value)
        return self.choice(value, other) if held is None else value if held else other

    def last_of(self, node: ast.BoolOp) -> ast.expr:
        *others, chosen = node.values
        if all(map(is_test, others)):
            return node
        for value in reversed(others):
            if is_test(value):
                chosen = placed(ast.IfExp(value, chosen, placed(ast.Constant(False), value)), node)
                continue
            made = self.choice(value, chosen)
            chosen = placed(ast.IfExp(made.test, chosen, made.body), node)
        return chosen

    def choice(self, value: ast.expr, other: ast.expr) -> ast.IfExp:
        if self.reads.repeatable(value) and not reads_item(value):
            return ast.IfExp(value, copied(value), other)
        temp = f"{CHOSEN}{self.fresh()}"
        return ast.IfExp(placed(ast.NamedExpr(store_name(temp, value), value), value), loaded(temp, value), other)


def tested_items(node: ast.Call) -> ast.GeneratorExp | ast.ListComp | None:
    made = node.args[0] if called_name(node) in ("any", "all") and len(node.args) == 1 else None
    if isinstance(made, ast.GeneratorExp | ast.ListComp) and isinstance(made.elt, ast.BoolOp):
        return made
    return None


def called_by_choice(node: ast.Call, chosen: ast.IfExp) -> ast.IfExp:
    other = placed(ast.Call(chosen.orelse, copied(node.args), copied(node.keywords)), node)
    return ast.IfExp(chosen.test, placed(ast.Call(chosen.body, node.args, node.keywords), node), other)


def as_branches(e: ast.expr) -> ast.If | None:
    orelse: list[ast.stmt] = []
    if isinstance(e, ast.IfExp):
        test, body = e.test, e.body
        orelse += [] if isinstance(e.orelse, ast.Constant) else [placed(ast.Expr(e.orelse), e.orelse)]
    elif isinstance(e, ast.BoolOp) and isinstance(e.values[-1], ast.Call):
        *first, body = e.values
        test = first[0] if len(first) == 1 else placed(ast.BoolOp(e.op, first), e)
        test = test if isinstance(e.op, ast.And) else placed(ast.UnaryOp(ast.Not(), test), e)
    else:
        return None
    return placed(ast.If(test, [placed(ast.Expr(body), body)], orelse), e)


def reads_item(e: ast.expr) -> bool:
    return any(isinstance(n, ast.Subscript) for n in walk(e))


def display_items(e: ast.expr) -> list[ast.expr] | None:
    items = e.values if isinstance(e, ast.Dict) else e.elts if isinstance(e, ast.List | ast.Tuple | ast.Set) else None
    whole = items is not None and not starred(items) and not (isinstance(e, ast.Dict) and None in e.keys)
    return items if whole else None


def is_test(e: ast.expr) -> bool:
    if isinstance(e, ast.BoolOp):
        return all(map(is_test, e.values))
    return isinstance(e, ast.Compare) or is_not(e) or called_name(e) in BOOL_CALLS
