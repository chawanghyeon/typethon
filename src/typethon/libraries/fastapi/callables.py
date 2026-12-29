import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import called_name
from typethon.syntax.names import untaken
from typethon.syntax.new_nodes import assigning, loaded
from typethon.syntax.walk import walk

Function = ast.FunctionDef | ast.AsyncFunctionDef
MARKERS = ("Depends", "Security")


def outside_body(stmt: ast.stmt) -> list[ast.AST]:
    if isinstance(stmt, ast.ClassDef):
        return [part for item in stmt.body for part in outside_body(item)]
    if not isinstance(stmt, Function):
        return [stmt]
    return [stmt.args, *stmt.decorator_list, *([] if stmt.returns is None else [stmt.returns])]


def dependency_of(call: ast.AST) -> ast.expr | None:
    if not isinstance(call, ast.Call) or called_name(call) not in MARKERS:
        return None
    return call.args[0] if call.args else next((kw.value for kw in call.keywords if kw.arg == "dependency"), None)


def give_dependency(call: ast.Call, given: ast.expr) -> None:
    if call.args:
        call.args[0] = given
    for kw in call.keywords:
        if kw.arg == "dependency":
            kw.value = given


def named_before(stmt: ast.stmt, classes: set[str], taken: set[str], errors: Diagnostics) -> list[ast.stmt]:
    found: list[ast.stmt] = []
    for node in [n for part in outside_body(stmt) for n in walk(part)]:
        made = dependency_of(node)
        if isinstance(node, ast.Call) and isinstance(made, ast.Call) and called_name(made) in classes:
            name = untaken(f"{called_name(made)}__made", taken)
            errors.shown[name] = source_text(made)
            found.append(assigning(name, made, made))
            give_dependency(node, loaded(name, made))
    return found


def name_made_callables(tree: ast.Module, errors: Diagnostics) -> None:
    classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    taken = {node.id for node in walk(tree) if isinstance(node, ast.Name)}
    tree.body = [part for stmt in tree.body for part in (*named_before(stmt, classes, taken, errors), stmt)]
