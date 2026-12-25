import ast
from collections import Counter

from typethon.syntax.astutil import placed
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import named
from typethon.syntax.names import attributes_in, names_within
from typethon.syntax.scopes import binding
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import Transformer, walk
from typethon.validate.entry_guard import is_main_guard, tests_name

DOC, FILE, NAME = "__doc__", "__file__", "__name__"
SCRIPT = "__main__"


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

    def visit_If(self, node: ast.If) -> ast.stmt:
        node.test = node.test if tests_name(node) else self.visit(node.test)
        node.body = [self.visit(s) for s in node.body]
        node.orelse = [self.visit(s) for s in node.orelse]
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return placed(ast.Constant(self.values[node.id]), node) if node.id in self.values else node


def entry_name(tree: ast.Module, module: str, served: bool) -> str | None:
    if served:
        return "main" if module == SCRIPT else module
    return SCRIPT if any(map(is_main_guard, tree.body)) else None


def write_file_names(tree: ast.Module, path: str | None, module: str | None) -> None:
    read = {name.id for name in names_within(tree)}
    given = {FILE: path, NAME: module}
    values: dict[str, str | None] = {name: text for name, text in given.items() if text is not None and name in read}
    if DOC in read:
        values[DOC] = text_of(tree.body)
    if values:
        FileNames(values).visit(tree)
    if DOC in attributes_in(tree):
        Docstrings(tree).visit(tree)
