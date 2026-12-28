import ast
from collections.abc import Iterator

from typethon.syntax.astutil import placed
from typethon.syntax.declarations import functions_in
from typethon.syntax.new_nodes import annotated_assign
from typethon.syntax.walk import Transformer, children

SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)


def own_scope(func: ast.FunctionDef) -> Iterator[ast.AST]:
    pending: list[ast.AST] = list(func.body)
    while pending:
        node = pending.pop()
        yield node
        own = node.target if isinstance(node, ast.comprehension) else None
        pending += [child for child in children(node) if child is not own and not isinstance(child, SCOPES)]


def position(node: ast.AST) -> tuple[int, int]:
    return getattr(node, "lineno", 0), getattr(node, "col_offset", 0)


def bare_declaration(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.AnnAssign)
        and node.value is None
        and isinstance(node.target, ast.Name)
        and node.simple == 1
    )


def first_assignment(nodes: list[ast.AST], decl: ast.AnnAssign) -> ast.Assign | None:
    assert isinstance(decl.target, ast.Name)
    stores = sorted(
        (
            n
            for n in nodes
            if isinstance(n, ast.Name)
            and n.id == decl.target.id
            and not isinstance(n.ctx, ast.Load)
            and position(n) > position(decl)
        ),
        key=position,
    )
    if not stores:
        return None
    return next(
        (n for n in nodes if isinstance(n, ast.Assign) and len(n.targets) == 1 and n.targets[0] is stores[0]), None
    )


class Declared(Transformer):
    def __init__(self, annotations: dict[int, ast.expr], dropped: set[int]) -> None:
        self.annotations = annotations
        self.dropped = dropped

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.stmt:
        if id(node) not in self.dropped:
            return node
        return placed(ast.Pass(), node)

    def visit_Assign(self, node: ast.Assign) -> ast.stmt:
        annotation = self.annotations.get(id(node))
        return node if annotation is None else annotated_assign(node, annotation)


def declare_before_assignment(root: ast.FunctionDef) -> None:
    for func in functions_in(root):
        declare_in(func)


def declare_in(func: ast.FunctionDef) -> None:
    nodes = list(own_scope(func))
    annotations: dict[int, ast.expr] = {}
    dropped: set[int] = set()
    for decl in [n for n in nodes if isinstance(n, ast.AnnAssign) and bare_declaration(n)]:
        found = first_assignment(nodes, decl)
        if found is not None and id(found) not in annotations:
            annotations[id(found)] = decl.annotation
            dropped.add(id(decl))
    if annotations:
        Declared(annotations, dropped).visit(func)
