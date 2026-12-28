import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.special import ANSWERS_OTHERS
from typethon.syntax.annotation_parts import QUOTED
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import bool_literal, is_not, named
from typethon.syntax.flow import may_fall_off
from typethon.syntax.new_nodes import indexed, loaded
from typethon.syntax.statements import (
    assigned_name,
    assigned_value,
    is_docstring,
    only_returned,
    replaced_in,
    undocumented,
)
from typethon.syntax.walk import Transformer, copied, walk

COMPARED = ("__eq__", "__ne__")
READS = (ast.Attribute, ast.Name, ast.Tuple, ast.expr_context)


def tests_class(e: ast.AST, param: str, cls: str) -> bool:
    if not (isinstance(e, ast.Call) and named(e.func, ("isinstance",)) and len(e.args) == 2):
        return False
    return named(e.args[0], (param,)) and named(e.args[1], (cls,))


class OwnClass(Transformer):
    def __init__(self, param: str, cls: str, answer: bool = True) -> None:
        self.param = param
        self.cls = cls
        self.answer = answer

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        return placed(ast.Constant(self.answer), node) if tests_class(node, self.param, self.cls) else node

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


class OtherClass(OwnClass):
    def __init__(self, receiver: str, param: str, cls: str) -> None:
        super().__init__(param, cls, answer=False)
        self.compared = {receiver, param}

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        self.generic_visit(node)
        names = {n.id for n in (node.left, *node.comparators) if isinstance(n, ast.Name)}
        if names != self.compared or not isinstance(node.ops[0], ast.Is | ast.IsNot):
            return node
        return placed(ast.Constant(isinstance(node.ops[0], ast.IsNot)), node)

    def visit_If(self, node: ast.If) -> ast.stmt | list[ast.stmt]:
        node.test = self.visit(node.test)
        if isinstance(node.test, ast.BoolOp):
            ends = isinstance(node.test.op, ast.Or)
            if any(bool_literal(v) is ends for v in node.test.values):
                node.test = placed(ast.Constant(ends), node.test)
        return super().visit_If(node)


def only_reads(s: ast.stmt, param: str) -> bool:
    value = assigned_value(s)
    if value is None or assigned_name(s) is None or isinstance(value, ast.Name):
        return False
    return all(isinstance(n, READS) and not named(n, (param,)) for n in walk(value))


def answers_others(node: ast.FunctionDef, cls: str) -> ast.stmt | None:
    receiver, param = (a.arg for a in node.args.args)
    other = OtherClass(receiver, param, cls)
    left = reached(replaced_in([copied(s) for s in undocumented(node.body)], other))
    found = [n for s in left for n in walk(s) if isinstance(n, ast.stmt) and not isinstance(n, ast.If | ast.Pass)]
    run = [s for s in found if not only_reads(s, param)]
    read = {assigned_name(s) for s in found if s not in run}
    names = {"NotImplemented", *(name for s in run if (name := assigned_name(s)) is not None and name not in read)}

    def unequal(s: ast.stmt) -> bool:
        value = s.value if isinstance(s, ast.Return) else assigned_value(s)
        return value is not None and (named(value, names) or bool_literal(value) is (node.name == "__ne__"))

    return next((s for s in run if not unequal(s)), None)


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
    vars(node)[ANSWERS_OTHERS] = answers_others(node, cls)
    node.body = reached(replaced_in(node.body, OwnClass(param, cls)))
    own: ast.expr = loaded(cls, node)
    if variables:
        given = [loaded(v, node) for v in variables]
        own = indexed(own, given[0] if len(given) == 1 else placed(ast.Tuple([*given], ast.Load()), node), node)
    vars(own)[QUOTED] = True
    params[1].annotation = own
