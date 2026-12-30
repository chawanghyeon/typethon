import ast
from collections import Counter

from typethon.diagnostics.errors import CompileError
from typethon.middle.literal_calls import LiteralCalls
from typethon.resolve.consteval import fold
from typethon.syntax.imports import imported_by
from typethon.syntax.names import is_store, plain_names, without_names
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import copied, own_nodes, walk
from typethon.validate.class_shape import constant
from typethon.validate.constant_shape import CONSTANT_OPERATORS
from typethon.validate.syntax import declared_globals

SCALAR = (ast.Constant, ast.Tuple, ast.Load)
WRITTEN = (*SCALAR, ast.List, ast.Set, ast.Dict)
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
Nodes = tuple[type[ast.AST], ...]


def holds_only(e: ast.expr, kinds: Nodes) -> bool:
    return all(isinstance(n, kinds) and not isinstance(getattr(n, "value", None), complex) for n in walk(e))


def assigned_once(tree: ast.Module) -> set[str]:
    nodes = own_nodes(tree)
    names = [n.id for n in nodes if is_store(n)]
    names += [n.name for n in nodes if isinstance(n, DEFINITIONS)]
    names += [i.path for n in nodes for i in imported_by(n)]
    return {name for name, count in Counter(names).items() if count == 1} - declared_globals(tree)


def reached_into(tree: ast.Module) -> set[str]:
    return set(plain_names(n.value for n in walk(tree) if isinstance(n, ast.Attribute | ast.Subscript)))


class Folded(Replaced):
    def computed(self, node: ast.UnaryOp | ast.BinOp) -> ast.expr:
        self.generic_visit(node)
        parts = [node.operand] if isinstance(node, ast.UnaryOp) else [node.left, node.right]
        if type(node.op) not in CONSTANT_OPERATORS or not all(holds_only(part, SCALAR) for part in parts):
            return node
        try:
            return fold(node)
        except (CompileError, TypeError):
            return node

    visit_UnaryOp = computed
    visit_BinOp = computed

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        return node


class Arguments(Replaced):
    def __init__(self, calls: LiteralCalls) -> None:
        super().__init__({})
        self.calls = calls
        self.scalars: dict[str, ast.expr] = {}
        self.written: dict[str, ast.expr] = {}
        self.made: dict[str, ast.expr] = {}

    def folded(self, e: ast.expr, known: dict[str, ast.expr]) -> ast.expr:
        return Folded(without_names(known, set[str]().union(*self.hidden))).visit(e)

    def learn(self, name: str, value: ast.expr, shared: bool) -> None:
        found = self.folded(copied(value), self.written)
        if self.calls.makes(found):
            self.made[name] = found
        if holds_only(found, SCALAR):
            self.scalars[name] = found
        if holds_only(found, SCALAR if shared else WRITTEN):
            self.written[name] = found

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.hidden.append({n.id for n in own_nodes(node) if is_store(n)})
        for item in node.body:
            if isinstance(item, ast.AnnAssign) and item.value is not None:
                item.value = self.folded(item.value, self.scalars)
        self.generic_visit(node)
        self.leave()
        return node

    def visit_arguments(self, node: ast.arguments) -> ast.arguments:
        node.defaults = [self.folded(e, self.scalars) for e in node.defaults]
        node.kw_defaults = [None if e is None else self.folded(e, self.scalars) for e in node.kw_defaults]
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if self.calls.picks(node.func):
            node.args = [self.folded(e, self.scalars) for e in node.args]
            for kw in node.keywords:
                known = {**self.scalars, **self.made} if kw.arg in self.calls.bounds else self.scalars
                kw.value = self.folded(kw.value, self.written if kw.arg in self.calls.displays else known)
        return node


def fold_constant_arguments(tree: ast.Module, calls: LiteralCalls) -> None:
    once, shared = assigned_once(tree), reached_into(tree)
    arguments = Arguments(calls)
    for stmt in tree.body:
        arguments.visit(stmt)
        found = constant(stmt)
        if found is not None and found[0] in once:
            arguments.learn(found[0], found[1].value, found[0] in shared)
