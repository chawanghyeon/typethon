import ast
from collections import Counter

from typethon.syntax.astutil import placed
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import named
from typethon.syntax.names import attributes_in, names_within
from typethon.syntax.scopes import binding
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import Transformer, walk

DOC, FILE = "__doc__", "__file__"


def text_of(body: list[ast.stmt]) -> str | None:
    if not body or not is_docstring(body[0]):
        return None
    values: dict[str, str | None] = {}
    exec(compile(ast.Module(body[:1], []), "<typethon>", "exec"), values)
    return values.get(DOC)


class Docstrings(Transformer):
    def __init__(self, tree: ast.Module) -> None:
        bound = Counter(held[1] for n in walk(tree) if (held := binding(n)) is not None)
        self.texts = {n.name: text_of(n.body) for n in tree.body if defines(n) and bound[n.name] == 1}

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if node.attr != DOC or not named(node.value, self.texts) or not isinstance(node.ctx, ast.Load):
            return node
        return placed(ast.Constant(self.texts[node.value.id]), node)


class FileNames(Transformer):
    def __init__(self, values: dict[str, str | None]) -> None:
        self.values = values

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.stmt:
        node.body = [self.visit(s) if isinstance(s, ast.FunctionDef | ast.AsyncFunctionDef) else s for s in node.body]
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return placed(ast.Constant(self.values[node.id]), node) if node.id in self.values else node


def write_file_names(tree: ast.Module, path: str | None) -> None:
    read = {name.id for name in names_within(tree)}
    values: dict[str, str | None] = {} if path is None or FILE not in read else {FILE: path}
    if DOC in read:
        values[DOC] = text_of(tree.body)
    if values:
        FileNames(values).visit(tree)
    if DOC in attributes_in(tree):
        Docstrings(tree).visit(tree)
