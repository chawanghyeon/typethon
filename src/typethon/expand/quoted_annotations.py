import ast
from collections.abc import Container
from typing import TypeVar

from typethon.syntax.annotation_parts import LITERAL, QUOTED, annotated_layer, ends_annotated, name_of
from typethon.syntax.astutil import parsed_at
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.imports import imports_in
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import Transformer, walk

E = TypeVar("E", ast.expr, ast.expr | None)


class Unquoting(Transformer):
    def __init__(self, imported: set[str], variables: set[str]) -> None:
        self.imported = imported
        self.nested = imported | variables

    def part(self, e: ast.expr) -> ast.expr:
        return self.without_quotes(e, self.nested)

    def opened(self, e: E) -> E:
        return self.without_quotes(e, self.imported)

    def without_quotes(self, e: E, known: Container[str]) -> E:
        text = None if e is None else string_literal(e)
        if e is None or text is None:
            return e if e is None else self.inside(e)
        try:
            made = parsed_at(text, e)
        except SyntaxError:
            return e
        if not any(isinstance(n, ast.Attribute) or named(n, known) for n in walk(made)):
            return e
        vars(made)[QUOTED] = True
        return self.inside(made)

    def inside(self, e: ast.expr) -> ast.expr:
        if isinstance(e, ast.BinOp):
            e.left, e.right = self.part(e.left), self.part(e.right)
        elif ends_annotated(e):
            held = annotated_layer(e)[0]
            if isinstance(e.slice, ast.Tuple):
                e.slice.elts[0] = self.part(held)
        elif isinstance(e, ast.Subscript) and name_of(e.value) != LITERAL:
            e.slice = self.part(e.slice)
        elif isinstance(e, ast.Tuple | ast.List):
            e.elts = [self.part(part) for part in e.elts]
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


def type_variables(tree: ast.Module) -> set[str]:
    pairs = [(assigned_name(node), assigned_value(node)) for node in tree.body]
    made = {name for name, value in pairs if isinstance(value, ast.Call) and name_of(value.func) == "TypeVar"}
    return {name for name in made if name is not None}


def unquote_annotations(tree: ast.Module) -> None:
    Unquoting({i.local for i in imports_in(tree)}, type_variables(tree)).visit(tree)
