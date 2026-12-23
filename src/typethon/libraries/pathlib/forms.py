import ast

from typethon.syntax.astutil import called, write_as
from typethon.syntax.import_forms import imports_module
from typethon.syntax.walk import Transformer, walk

MODULE = "pathlib"
OPEN = "open"


def defines_open(tree: ast.Module) -> bool:
    return any(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == OPEN for n in walk(tree))


class OpenedPaths(Transformer):
    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if not isinstance(node.func, ast.Attribute) or node.func.attr != OPEN:
            return node
        made = called(OPEN, [node.func.value, *node.args], node)
        made.keywords = node.keywords
        write_as(made, node)
        return made


def lower_paths(tree: ast.Module) -> None:
    if imports_module(tree, MODULE) and not defines_open(tree):
        OpenedPaths().visit(tree)
