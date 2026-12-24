import ast

from typethon.syntax.astutil import write_as
from typethon.syntax.expressions import named
from typethon.syntax.import_forms import imports_module
from typethon.syntax.imports import imports_in
from typethon.syntax.new_nodes import called
from typethon.syntax.walk import Transformer, walk

MODULE = "pathlib"
OPEN = "open"


def defines_open(tree: ast.Module) -> bool:
    return any(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == OPEN for n in walk(tree))


class OpenedPaths(Transformer):
    def __init__(self, modules: set[str]) -> None:
        self.modules = modules

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        f = node.func
        if not isinstance(f, ast.Attribute) or f.attr != OPEN or named(f.value, self.modules):
            return node
        made = called(OPEN, [f.value, *node.args], node)
        made.keywords = node.keywords
        write_as(made, node)
        return made


def lower_paths(tree: ast.Module) -> None:
    if imports_module(tree, MODULE) and not defines_open(tree):
        OpenedPaths({i.local for i in imports_in(tree) if i.whole}).visit(tree)
