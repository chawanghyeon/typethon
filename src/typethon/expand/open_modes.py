import ast

from typethon.syntax.astutil import placed
from typethon.syntax.expressions import leaves, string_literal
from typethon.syntax.new_nodes import constants_at, loaded
from typethon.syntax.scopes import Scope, global_names, scope_table
from typethon.syntax.statements import assigned_name, assigned_target, assigned_value
from typethon.syntax.walk import walk

OPEN = "open"
MODES = frozenset("rwxabt+")
Definition = ast.FunctionDef | ast.AsyncFunctionDef


def opening_arguments(node: ast.AST) -> list[ast.expr]:
    if not isinstance(node, ast.Call):
        return []
    name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
    return [*node.args, *(k.value for k in node.keywords)] if name == OPEN else []


def modes_written(value: ast.expr) -> list[str]:
    texts = [string_literal(leaf) or "" for leaf in leaves(value)]
    return texts if all(text and MODES.issuperset(text) for text in texts) else []


def modes_given(function: Definition, scope: Scope) -> dict[str, list[str]]:
    given: dict[str, list[str]] = {}
    known: list[ast.expr | None] = []
    for node in walk(function):
        if not isinstance(node, ast.Assign | ast.AnnAssign):
            continue
        name, value, target = assigned_name(node), assigned_value(node), assigned_target(node)
        modes = [] if name is None or value is None else modes_written(value)
        if name is not None and modes and target in scope.sites.get(name, []):
            known.append(target)
            given.setdefault(name, []).extend(modes)
    elsewhere = global_names(walk(function), ast.Nonlocal)
    return {
        name: list(dict.fromkeys(modes))
        for name, modes in given.items()
        if name not in elsewhere and name in scope.sites and all(site in known for site in scope.sites[name])
    }


def choice(name: ast.Name, modes: list[str]) -> ast.expr:
    made, compared = constants_at([modes[0], modes[0]], name)
    if len(modes) == 1:
        return made
    test = placed(ast.Compare(loaded(name.id, name), [ast.Eq()], [compared]), name)
    return placed(ast.IfExp(test, made, choice(name, modes[1:])), name)


def write_modes(function: Definition, calls: list[ast.Call]) -> None:
    scope = scope_table(function)
    given = modes_given(function, scope)

    def written(e: ast.expr) -> ast.expr:
        if not isinstance(e, ast.Name) or e.id not in given or e not in scope.reads:
            return e
        modes = given[e.id]
        return choice(e, modes if len(modes) > 1 else modes * 2)

    for call in calls:
        call.args = [written(a) for a in call.args]
        for keyword in call.keywords:
            keyword.value = written(keyword.value)


def write_open_modes(tree: ast.Module) -> None:
    for function in walk(tree):
        if not isinstance(function, Definition):
            continue
        found = [n for n in walk(function) if any(isinstance(a, ast.Name) for a in opening_arguments(n))]
        calls = [n for n in found if isinstance(n, ast.Call)]
        if calls:
            write_modes(function, calls)
