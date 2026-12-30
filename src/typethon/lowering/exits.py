import ast
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.syntax.annotation_parts import union_parts, unquoted
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import compares_identity, is_false, is_none, named
from typethon.syntax.flow import may_fall_off
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.walk import Transformer, copied
from typethon.validate.function_rules import values_returned

FAILED = "$failed"
NAMES = ("__name__", "__qualname__")
Method = ast.FunctionDef | ast.AsyncFunctionDef


def transform(method: Method, visitor: Transformer) -> None:
    method.body[:] = map(visitor.visit, method.body)


class Tested(Transformer):
    def __init__(self, names: tuple[str, ...]) -> None:
        self.names = names
        self.read = False

    def test(self, at: ast.expr, failed: bool) -> ast.expr:
        flag = loaded(FAILED, at)
        return flag if failed else placed(ast.UnaryOp(ast.Not(), flag), at)

    def tested(self, e: ast.expr) -> ast.expr:
        return self.test(e, True) if named(e, self.names) else self.visit(e)

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        against_none = len(node.ops) == 1 and compares_identity(node) and is_none(node.comparators[0])
        if against_none and named(node.left, self.names):
            return self.test(node, isinstance(node.ops[0], ast.IsNot))
        self.generic_visit(node)
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        if isinstance(node.op, ast.Not) and named(node.operand, self.names):
            return self.test(node, False)
        self.generic_visit(node)
        return node

    def visit_If(self, node: ast.If | ast.IfExp) -> ast.AST:
        node.test = self.tested(node.test)
        self.generic_visit(node)
        return node

    visit_IfExp = visit_If

    def visit_Name(self, node: ast.Name) -> ast.Name:
        self.read = self.read or node.id in self.names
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


@dataclass(frozen=True)
class Exit:
    reads: bool = False
    swallows: bool = False

    def beside(self, other: "Exit") -> "Exit":
        return Exit(self.reads or other.reads, self.swallows or other.swallows)


PLAIN = Exit()


class Read(Tested):
    def __init__(self, kind: str, value: str, trace: str) -> None:
        super().__init__((kind, value, trace))
        self.kind = kind
        self.value = value

    def test(self, at: ast.expr, failed: bool) -> ast.expr:
        op, absent = ast.IsNot() if failed else ast.Is(), placed(ast.Constant(None), at)
        return placed(ast.Compare(loaded(self.value, at), [op], [absent]), at)

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.expr:
        node.values = [self.tested(v) for v in node.values]
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if named(node.func, ("issubclass",)) and len(node.args) == 2 and named(node.args[0], (self.kind,)):
            return called("isinstance", [loaded(self.value, node.args[0]), node.args[1]], node)
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if node.attr in NAMES and named(node.value, (self.kind,)):
            node.value = called("type", [loaded(self.value, node)], node.value)
            return node
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id in self.names and node.id != self.value:
            tests = f"`isinstance({self.value}, ValueError)` tests its class"
            told = tests if node.id == self.kind else f"`print(repr({self.value}))` prints it"
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                f"`{node.id}` of an `__exit__` is not a value of its own in typethon",
                help_only(f"test it against None, or read the exception itself, `{self.value}`: {told}"),
            )
        return node


class Swallowing(Transformer):
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        return node

    def visit_Return(self, node: ast.Return) -> ast.Return:
        if node.value is None or is_none(node.value):
            node.value = placed(ast.Constant(False), node)
        return node


def only_tested(method: Method) -> bool:
    visitor = Tested(tuple(a.arg for a in method.args.args[1:]))
    transform(copied(method), visitor)
    return not visitor.read


def exit_of(method: Method) -> Exit:
    swallows = any(not is_none(value) and not is_false(value) for value in values_returned(method))
    return Exit(swallows or not only_tested(method), swallows)


def returns_truth(method: Method) -> None:
    assert method.returns is not None
    returns = unquoted(method.returns)
    parts = union_parts(returns) or [returns]
    if not all(is_none(part) or named(part, ("bool",)) for part in parts):
        raise error_at(method.returns, Code.INVALID_RETURN_TYPE, f"`{method.name}` returns a bool or None")


def lower_exit(method: Method, kind: Exit) -> None:
    returns_truth(method)
    assert method.returns is not None
    if kind.reads:
        read_exit(method, kind.swallows)
        return
    receiver, *given = method.args.args
    transform(method, Tested(tuple(g.arg for g in given)))
    transform(method, ExitReturns())
    method.args.args = [receiver, placed(ast.arg(FAILED, loaded("bool", method)), method)]
    method.returns = placed(ast.Constant(None), method.returns)


def read_exit(method: Method, swallows: bool) -> None:
    receiver, kind, value, trace = method.args.args
    transform(method, Read(kind.arg, value.arg, trace.arg))
    transform(method, Swallowing() if swallows else ExitReturns())
    held = ast.BinOp(loaded("BaseException", value), ast.BitOr(), placed(ast.Constant(None), value))
    method.args.args = [receiver, placed(ast.arg(value.arg, placed(held, value)), value)]
    if swallows and may_fall_off(method.body):
        method.body.append(placed(ast.Return(placed(ast.Constant(False), method.body[-1])), method.body[-1]))
    assert method.returns is not None
    method.returns = loaded("bool", method.returns) if swallows else placed(ast.Constant(None), method.returns)
