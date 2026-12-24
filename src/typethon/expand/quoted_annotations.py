import ast
from collections.abc import Container
from typing import TypeVar

from typethon.syntax.annotation_parts import LITERAL, QUOTED, annotated_layer, ends_annotated, name_of
from typethon.syntax.astutil import parsed_at
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.imports import imports_in
from typethon.syntax.walk import Transformer, walk

E = TypeVar("E", ast.expr, ast.expr | None)


class Unquoting(Transformer):
    def __init__(self, imported: Container[str]) -> None:
        self.imported = imported

    def opened(self, e: E) -> E:
        text = None if e is None else string_literal(e)
        if e is None or text is None:
            return e if e is None else self.inside(e)
        try:
            made = parsed_at(text, e)
        except SyntaxError:
            return e
        if not any(isinstance(n, ast.Attribute) or named(n, self.imported) for n in walk(made)):
            return e
        vars(made)[QUOTED] = True
        return self.inside(made)

    def inside(self, e: ast.expr) -> ast.expr:
        if isinstance(e, ast.BinOp):
            e.left, e.right = self.opened(e.left), self.opened(e.right)
        elif ends_annotated(e):
            held = annotated_layer(e)[0]
            if isinstance(e.slice, ast.Tuple):
                e.slice.elts[0] = self.opened(held)
        elif isinstance(e, ast.Subscript) and name_of(e.value) != LITERAL:
            e.slice = self.opened(e.slice)
        elif isinstance(e, ast.Tuple | ast.List):
            e.elts = [self.opened(part) for part in e.elts]
        return e

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        node.returns = self.opened(node.returns)
        self.generic_visit(node)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        node.returns = self.opened(node.returns)
        self.generic_visit(node)
        return node

    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.annotation = self.opened(node.annotation)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AnnAssign:
        node.annotation = self.opened(node.annotation)
        self.generic_visit(node)
        return node


def unquote_annotations(tree: ast.Module) -> None:
    Unquoting({i.local for i in imports_in(tree)}).visit(tree)
