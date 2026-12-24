import ast

from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import store_name


def each_of(name: str, source: ast.expr, at: ast.AST) -> ast.comprehension:
    return ast.comprehension(store_name(name, at), source, [], 0)


def stored_pair(first: str, second: str, at: ast.AST) -> ast.Tuple:
    return placed(ast.Tuple([store_name(first, at), store_name(second, at)], ast.Store()), at)


def items_written(source: ast.expr, at: ast.AST | None = None) -> ast.expr:
    if isinstance(source, ast.GeneratorExp):
        return placed(ast.ListComp(source.elt, source.generators), at or source)
    return source
