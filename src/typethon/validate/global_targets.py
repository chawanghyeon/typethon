import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.new_nodes import assigning, loaded
from typethon.syntax.walk import Transformer, walk

APART = "$global_"


class GlobalTargets(Transformer):
    def __init__(self, names: frozenset[str], errors: Diagnostics) -> None:
        self.names = names
        self.errors = errors
        self.made = 0

    def kept_apart(self, target: ast.expr) -> list[ast.stmt]:
        stored = [n for n in walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
        made: list[ast.stmt] = []
        for name in stored:
            if name.id in self.names:
                self.made += 1
                apart = f"{APART}{name.id}${self.made}"
                self.errors.shown[apart] = name.id
                made.append(assigning(name.id, loaded(apart, name), name))
                name.id = apart
        return made

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.stmt:
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        parts = [t for t in node.targets if isinstance(t, ast.Tuple | ast.List)]
        return [node, *(s for t in parts for s in self.kept_apart(t))]

    def visit_For(self, node: ast.For | ast.AsyncFor) -> ast.stmt:
        self.generic_visit(node)
        node.body = [*self.kept_apart(node.target), *node.body]
        return node

    def visit_AsyncFor(self, node: ast.AsyncFor) -> ast.stmt:
        return self.visit_For(node)

    def visit_With(self, node: ast.With | ast.AsyncWith) -> ast.stmt:
        self.generic_visit(node)
        bound = [item.optional_vars for item in node.items if item.optional_vars is not None]
        node.body = [*(s for target in bound for s in self.kept_apart(target)), *node.body]
        return node

    def visit_AsyncWith(self, node: ast.AsyncWith) -> ast.stmt:
        return self.visit_With(node)
