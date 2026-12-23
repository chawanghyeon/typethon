import ast
from collections import Counter

from typethon.diagnostics.errors import CompileError
from typethon.models.types import CONSTRUCTORS
from typethon.resolve.consteval import fold
from typethon.syntax.astutil import is_store, named, own_nodes, plain_names, without_names
from typethon.syntax.import_forms import imported_modules, local_name
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import copied, walk
from typethon.validate.class_shape import constant
from typethon.validate.syntax import CONSTANT_OPERATORS, declared_globals
from typethon.web.params import MARKERS, Imports, unit_of

LIBRARIES = ("fastapi", "pydantic", "pydantic_settings", "sqlmodel")
TAKERS = ("AliasChoices", "Field", "StringConstraints", "UrlConstraints", *CONSTRUCTORS)
SHOWN = ("examples", "json_schema_extra", "openapi_examples")
SCALAR = (ast.Constant, ast.Tuple, ast.Load)
WRITTEN = (*SCALAR, ast.List, ast.Set, ast.Dict)
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
Nodes = tuple[type[ast.AST], ...]


def holds_only(e: ast.expr, kinds: Nodes) -> bool:
    return all(isinstance(n, kinds) and not isinstance(getattr(n, "value", None), complex) for n in walk(e))


def uses_library(tree: ast.Module) -> bool:
    modules = [n.module or "" for n in tree.body if isinstance(n, ast.ImportFrom) and not n.level]
    modules += imported_modules(tree)
    return any(module.partition(".")[0] in LIBRARIES for module in modules)


def assigned_once(tree: ast.Module) -> set[str]:
    nodes = own_nodes(tree)
    names = [n.id for n in nodes if is_store(n)]
    names += [n.name for n in nodes if isinstance(n, DEFINITIONS)]
    names += [local_name(a) for n in nodes if isinstance(n, ast.Import | ast.ImportFrom) for a in n.names]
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
    def __init__(self, imports: Imports) -> None:
        super().__init__({})
        self.imports = imports
        self.scalars: dict[str, ast.expr] = {}
        self.written: dict[str, ast.expr] = {}

    def folded(self, e: ast.expr, known: dict[str, ast.expr]) -> ast.expr:
        return Folded(without_names(known, set[str]().union(*self.hidden))).visit(e)

    def learn(self, name: str, value: ast.expr, shared: bool) -> None:
        found = self.folded(copied(value), self.written)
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
        if named(node.func, TAKERS) or self.imports.web_name(node.func) in MARKERS:
            node.args = [self.folded(e, self.scalars) for e in node.args]
            for kw in node.keywords:
                kw.value = self.folded(kw.value, self.written if kw.arg in SHOWN else self.scalars)
        return node


def fold_constant_arguments(tree: ast.Module) -> None:
    if not uses_library(tree):
        return
    once, shared = assigned_once(tree), reached_into(tree)
    arguments = Arguments(unit_of(tree).imports)
    for stmt in tree.body:
        arguments.visit(stmt)
        found = constant(stmt)
        if found is not None and found[0] in once:
            arguments.learn(found[0], found[1].value, found[0] in shared)
