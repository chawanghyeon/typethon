import ast

from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import annotated_assign
from typethon.syntax.statements import assigned_name, assigned_names
from typethon.syntax.walk import copied


def declared_alone(node: ast.stmt) -> ast.Name | None:
    if not isinstance(node, ast.AnnAssign) or node.value is not None or not node.simple:
        return None
    return node.target if isinstance(node.target, ast.Name) else None


def shared_freely(e: ast.expr) -> bool:
    return isinstance(e, ast.Constant) or (isinstance(e, ast.Tuple) and all(map(shared_freely, e.elts)))


def annotated(node: ast.stmt, waiting: dict[str, ast.AnnAssign], left_out: list[ast.stmt]) -> list[ast.stmt]:
    if not isinstance(node, ast.Assign) or waiting.keys().isdisjoint(assigned_names(node)):
        return [node]
    if len(node.targets) > 1 and not shared_freely(node.value):
        return [node]
    alone = [placed(ast.Assign([target], copied(node.value)), node) for target in node.targets]
    if any(assigned_name(step) is None for step in alone):
        return [node]
    steps: list[ast.stmt] = []
    for step in alone:
        declaration = waiting.pop(assigned_name(step) or "", None)
        left_out += [] if declaration is None else [declaration]
        steps.append(step if declaration is None else annotated_assign(step, declaration.annotation))
    return steps


def write_declared(tree: ast.Module) -> None:
    waiting: dict[str, ast.AnnAssign] = {}
    left_out: list[ast.stmt] = []
    body: list[ast.stmt] = []
    for node in tree.body:
        name = declared_alone(node)
        if name is not None and isinstance(node, ast.AnnAssign):
            waiting.setdefault(name.id, node)
        body += annotated(node, waiting, left_out)
    tree.body = [node for node in body if node not in left_out]
