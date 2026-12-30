import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.syntax.annotation_parts import unquoted
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import compares_identity, is_false, is_none, named
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import Transformer

FAILED = "$failed"
Method = ast.FunctionDef | ast.AsyncFunctionDef


def transform(method: Method, visitor: Transformer) -> None:
    method.body[:] = map(visitor.visit, method.body)


class Tested(Transformer):
    def __init__(self, names: set[str]) -> None:
        self.names = names

    def failed(self, node: ast.AST, negated: bool) -> ast.expr:
        flag = loaded(FAILED, node)
        return placed(ast.UnaryOp(ast.Not(), flag), node) if negated else flag

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        tested = len(node.ops) == 1 and compares_identity(node) and is_none(node.comparators[0])
        if tested and named(node.left, self.names):
            return self.failed(node, isinstance(node.ops[0], ast.Is))
        self.generic_visit(node)
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        if isinstance(node.op, ast.Not) and named(node.operand, self.names):
            return self.failed(node, True)
        self.generic_visit(node)
        return node

    def visit_If(self, node: ast.If | ast.IfExp) -> ast.AST:
        if named(node.test, self.names):
            node.test = self.failed(node.test, False)
        self.generic_visit(node)
        return node

    visit_IfExp = visit_If

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id in self.names:
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                f"`{node.id}` is the exception an `__exit__` receives, which typethon can only test against None",
                help_only(f"write `{node.id} is None` or `{node.id} is not None`"),
            )
        return node


class ExitReturns(Transformer):
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        return node

    def visit_Return(self, node: ast.Return) -> ast.Return:
        value = node.value
        if value is not None and not is_none(value) and not is_false(value):
            raise error_at(
                node,
                Code.INVALID_RETURN_TYPE,
                "an `__exit__` returns None or False here; one that returns True swallows the exception",
                help_only("a `@contextmanager` function swallows an exception with `except` around its `yield`"),
            )
        node.value = None
        return node


def lower_exit(method: Method) -> None:
    assert method.returns is not None
    returns = unquoted(method.returns)
    if not (is_none(returns) or named(returns, ("bool",))):
        raise error_at(method.returns, Code.INVALID_RETURN_TYPE, f"`{method.name}` returns None or False here")
    receiver, *given = method.args.args
    transform(method, Tested({g.arg for g in given}))
    transform(method, ExitReturns())
    method.args.args = [receiver, placed(ast.arg(FAILED, loaded("bool", method)), method)]
    method.returns = placed(ast.Constant(None), method.returns)
