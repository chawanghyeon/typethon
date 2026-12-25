import ast
from collections.abc import Mapping

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.import_forms import imported_path
from typethon.syntax.imports import Imported, drop_imports, imports_in
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import Transformer, visit_items, walk
from typethon.validate.special_methods import EXITS

MODULE = "types"
TRACEBACK = f"{MODULE}.TracebackType"
MISPLACED = (
    "typethon keeps no stack frames, so a traceback is a value nothing gives: `TracebackType` is only the type of the "
    "last parameter of `__exit__` and `__aexit__`"
)
INSTEAD = "keep the exception itself, as `error: Exception`"


def path_of(i: Imported) -> str | None:
    if not i.absolute or i.module != MODULE:
        return None
    if i.whole:
        return MODULE
    return TRACEBACK if i.name == "TracebackType" else None


class Tracebacks(Transformer):
    def __init__(self, imported: Mapping[str, str], errors: Diagnostics) -> None:
        self.imported = imported
        self.errors = errors
        self.found = False

    def is_traceback(self, node: ast.AST) -> bool:
        return isinstance(node, ast.expr) and imported_path(node, self.imported) == TRACEBACK

    def function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.stmt:
        for arg in node.args.args if node.name in EXITS else []:
            written = arg.annotation
            if written is not None and any(map(self.is_traceback, walk(written))):
                self.found = True
                arg.annotation = loaded("object", written)
        self.generic_visit(node)
        return node

    visit_FunctionDef = function
    visit_AsyncFunctionDef = function

    def visit_Name(self, node: ast.Name) -> ast.Name:
        self.refuse(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.Attribute:
        self.refuse(node)
        self.generic_visit(node)
        return node

    def refuse(self, node: ast.expr) -> None:
        if self.is_traceback(node):
            self.found = True
            self.errors.unsupported(node, MISPLACED, INSTEAD)


def read_tracebacks(tree: ast.Module, errors: Diagnostics) -> None:
    imported = {i.path: path for i in imports_in(tree) if (path := path_of(i)) is not None}
    if not imported:
        return
    tracebacks = Tracebacks(imported, errors)
    visit_items(tree, tracebacks.visit, errors)
    used = read_names(tree)
    drop_imports(tree, lambda i: path_of(i) == TRACEBACK)
    if tracebacks.found:
        drop_imports(tree, lambda i: path_of(i) == MODULE and i.local not in used)
