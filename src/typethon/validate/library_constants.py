import ast

from typethon.middle.library import Libraries
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import access_path, dotted_name
from typethon.syntax.names import is_store
from typethon.syntax.scopes import names_module
from typethon.syntax.walk import Transformer, walk

DESCRIBED = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def literal(e: ast.expr) -> object:
    try:
        return ast.literal_eval(e)
    except (ValueError, TypeError):
        return None


def part_of(whole: object, index: ast.expr) -> object:
    if not isinstance(whole, tuple):
        return None
    if isinstance(index, ast.Slice):
        end = literal(index.upper) if index.upper is not None else None
        return whole[:end] if index.lower is None and index.step is None and isinstance(end, int) else None
    at = literal(index)
    return whole[at] if isinstance(at, int) and -len(whole) <= at < len(whole) else None


def binds(tree: ast.AST, name: str) -> bool:
    return any(
        (isinstance(n, ast.arg) and n.arg == name)
        or (is_store(n) and n.id == name)
        or (isinstance(n, DESCRIBED) and n.name == name)
        for n in walk(tree)
    )


class ModuleConstants(Transformer):
    def __init__(self, tree: ast.Module, libraries: Libraries) -> None:
        self.tree = tree
        self.libraries = libraries
        self.within: list[ast.FunctionDef] = []
        self.used: list[tuple[str, ast.Attribute]] = []

    def read_in(self, stmt: ast.stmt) -> list[tuple[str, ast.Attribute]]:
        self.used = []
        self.visit(stmt)
        return self.used

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self.within.append(node)
        self.generic_visit(node)
        self.within.pop()
        return node

    def shadowed(self, first: ast.expr) -> bool:
        if not isinstance(first, ast.Name) or names_module(first):
            return False
        tops = [n for n in self.tree.body if not isinstance(n, DESCRIBED) or n.name == first.id]
        return any(binds(node, first.id) for node in (*self.within, *tops))

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        held = part_of(self.libraries.facts.get(dotted_name(node.value) or ""), node.slice)
        if held is None or self.shadowed(access_path(node.value)[0]):
            self.generic_visit(node)
            return node
        return placed(ast.parse(repr(held), mode="eval").body, node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        path = dotted_name(node) if isinstance(node.ctx, ast.Load) else None
        value = None if path is None else self.libraries.constants.get(path)
        if path is None or value is None or self.shadowed(access_path(node)[0]):
            self.generic_visit(node)
            return node
        self.used.append((path, node))
        return placed(ast.Constant(value), node)
