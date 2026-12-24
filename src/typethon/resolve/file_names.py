import ast

from typethon.syntax.astutil import placed
from typethon.syntax.names import names_within
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import Transformer

DOC, FILE = "__doc__", "__file__"


def text_of(tree: ast.Module) -> str | None:
    values: dict[str, str | None] = {}
    exec(compile(ast.Module(tree.body[:1], []), "<typethon>", "exec"), values)
    return values.get(DOC)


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
        values[DOC] = text_of(tree) if tree.body and is_docstring(tree.body[0]) else None
    if values:
        FileNames(values).visit(tree)
