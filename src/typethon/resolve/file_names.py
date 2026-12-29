import ast
from collections import Counter

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.diagnostics.load_order import SCRIPT
from typethon.syntax.annotation_parts import name_of
from typethon.syntax.astutil import placed
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import named
from typethon.syntax.names import attributes_in, names_within
from typethon.syntax.scopes import binding
from typethon.syntax.statements import docstring_of, python_doc
from typethon.syntax.walk import Transformer, walk
from typethon.validate.entry_guard import is_main_guard, tests_name

DOC, FILE, NAME = "__doc__", "__file__", "__name__"


def text_of(body: list[ast.stmt]) -> str | None:
    return python_doc(docstring_of(body[0])) if body else None


def is_built_on(node: ast.stmt, name: str) -> bool:
    parts = [*node.bases, *node.decorator_list] if isinstance(node, ast.ClassDef) else []
    return any(name_of(p.func if isinstance(p, ast.Call) else p) == name for p in parts)


def shown_doc(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> str | None:
    written = text_of(node.body)
    if written is not None or not is_built_on(node, "NamedTuple"):
        return written
    fields = [s.target.id for s in node.body if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name)]
    return f"{node.name}({', '.join(fields)})"


class Docstrings(Transformer):
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        bound = Counter(held[1] for n in walk(tree) if (held := binding(n)) is not None)
        own = [n for n in tree.body if defines(n) and bound[n.name] == 1]
        self.texts = {n.name: shown_doc(n) for n in own}
        self.made = {n.name for n in own if is_built_on(n, "dataclass") and not self.texts[n.name]}
        self.errors = errors

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if node.attr != DOC or not named(node.value, self.texts) or not isinstance(node.ctx, ast.Load):
            return node
        name = node.value.id
        if name in self.made:
            message = f"`{name}` has no docstring, and CPython makes one of the fields of a dataclass and their types"
            advice = help_only(f"write a docstring in `{name}`")
            self.errors.record(error_at(node, Code.UNRESOLVED_ATTRIBUTE, message, advice))
        return placed(ast.Constant(self.texts[name]), node)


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


def write_file_names(tree: ast.Module, path: str | None, module: str | None, errors: Diagnostics) -> None:
    read = {name.id for name in names_within(tree)}
    given = {FILE: path, NAME: module}
    values: dict[str, str | None] = {name: text for name, text in given.items() if text is not None and name in read}
    if DOC in read:
        values[DOC] = text_of(tree.body)
    if values:
        FileNames(values).visit(tree)
    if DOC in attributes_in(tree):
        Docstrings(tree, errors).visit(tree)
