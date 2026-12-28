import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.syntax.annotation_parts import QUOTED
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import bool_literal, is_not, named
from typethon.syntax.flow import may_fall_off
from typethon.syntax.new_nodes import indexed, loaded
from typethon.syntax.statements import is_docstring, only_returned, replaced_in
from typethon.syntax.walk import Transformer, walk

COMPARED = ("__eq__", "__ne__")


def tests_class(e: ast.AST, param: str, cls: str) -> bool:
    if not (isinstance(e, ast.Call) and named(e.func, ("isinstance",)) and len(e.args) == 2):
        return False
    return named(e.args[0], (param,)) and named(e.args[1], (cls,))


class OwnClass(Transformer):
    def __init__(self, param: str, cls: str) -> None:
        self.param = param
        self.cls = cls

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        return placed(ast.Constant(True), node) if tests_class(node, self.param, self.cls) else node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        self.generic_visit(node)
        answer = bool_literal(node.operand) if is_not(node) else None
        return node if answer is None else placed(ast.Constant(not answer), node)

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.expr:
        self.generic_visit(node)
        ends = isinstance(node.op, ast.Or)
        left = [v for v in node.values if bool_literal(v) is not (not ends)]
        stop = next((k for k, v in enumerate(left) if bool_literal(v) is ends), None)
        node.values = left if stop is None else left[: stop + 1]
        if not node.values:
            return placed(ast.Constant(not ends), node)
        return node.values[0] if len(node.values) == 1 else node

    def visit_IfExp(self, node: ast.IfExp) -> ast.expr:
        self.generic_visit(node)
        answer = bool_literal(node.test)
        return node if answer is None else node.body if answer else node.orelse

    def visit_If(self, node: ast.If) -> ast.stmt | list[ast.stmt]:
        node.test = self.visit(node.test)
        node.body, node.orelse = replaced_in(node.body, self), replaced_in(node.orelse, self)
        answer = bool_literal(node.test)
        return node if answer is None else node.body if answer else node.orelse


def reached(body: list[ast.stmt]) -> list[ast.stmt]:
    end = next((k for k in range(1, len(body)) if not may_fall_off(body[:k])), len(body))
    return body[:end]


def says_not_equal(cls: ast.ClassDef, node: ast.stmt) -> bool:
    if not isinstance(node, ast.FunctionDef):
        return False
    value = only_returned([s for s in node.body if not is_docstring(s)])
    names = [a.arg for a in node.args.args]
    if node.name != "__ne__" or value is None or not is_not(value) or len(names) != 2 or node.decorator_list:
        return False
    test, equal = value.operand, any(isinstance(m, ast.FunctionDef) and m.name == "__eq__" for m in cls.body)
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
        return named(test.left, (names[0],)) and named(test.comparators[0], (names[1],))
    asked = test.func if isinstance(test, ast.Call) and len(test.args) == 1 and not test.keywords else None
    if not equal or not isinstance(asked, ast.Attribute) or asked.attr != "__eq__" or not isinstance(test, ast.Call):
        return False
    return named(asked.value, (names[0],)) and named(test.args[0], (names[1],))


def compare_own_class(cls: str, variables: tuple[str, ...], node: ast.FunctionDef) -> None:
    params = node.args.args
    if node.name not in COMPARED or len(params) != 2 or not named(params[1].annotation, ("object",)):
        return
    param = params[1].arg
    if not any(tests_class(n, param, cls) for s in node.body for n in walk(s)):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            f"`{node.name}` compares objects of `{cls}`, so it starts by testing the class of `{param}`",
            help_only(f"start with `if not isinstance({param}, {cls}): return NotImplemented`"),
        )
    node.body = reached(replaced_in(node.body, OwnClass(param, cls)))
    own: ast.expr = loaded(cls, node)
    if variables:
        given = [loaded(v, node) for v in variables]
        own = indexed(own, given[0] if len(given) == 1 else placed(ast.Tuple([*given], ast.Load()), node), node)
    vars(own)[QUOTED] = True
    params[1].annotation = own
