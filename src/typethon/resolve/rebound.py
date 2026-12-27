import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.resolve.project_rename import Binding, Unit
from typethon.syntax.names import is_store
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import own_nodes, walk

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
CHANGED_IN_PLACE = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)


def kept_objects(tree: ast.Module) -> set[str]:
    return {assigned_name(s) or "" for s in tree.body if isinstance(assigned_value(s), CHANGED_IN_PLACE)}


def stored_names(node: ast.AST, kept: set[str]) -> set[str]:
    added = {id(n.target) for n in own_nodes(node) if isinstance(n, ast.AugAssign)}
    return {n.id for n in own_nodes(node) if is_store(n) and not (id(n) in added and n.id in kept)}


def rebound_names(tree: ast.Module) -> dict[str, str]:
    kept, found = kept_objects(tree), dict[str, str]()
    for func in walk(tree):
        if isinstance(func, FUNCTIONS):
            declared = {name for n in own_nodes(func) if isinstance(n, ast.Global) for name in n.names}
            found = dict.fromkeys(declared & stored_names(func, kept), func.name) | found if declared else found
    return found


def keep_import(unit: Unit, node: ast.stmt, bound: Binding, units: dict[str, Unit]) -> None:
    home, name = units[bound.module], bound.name or ""
    by = home.rebound.get(name)
    if by is None or home is unit:
        return
    leaf = home.key.rpartition(".")[2]
    message = f"`{by}` in `{home.label}` gives `{name}` another value, and CPython keeps the one of this import here"
    advice = help_only(f"import the module, and read `{leaf}.{name}` where it is used")
    raise error_at(node, Code.INVALID_IMPORT, message, advice)


def keep_as_imported(unit: Unit, node: ast.stmt, units: dict[str, Unit]) -> None:
    name = node.target.id if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) else ""
    bound = unit.namespace.get(name, Binding(unit.key))
    home = units[bound.module]
    if home is unit or bound.name is None or bound.name in kept_objects(home.tree):
        return
    message = f"`{name}` is imported, and CPython would give this file a `{name}` of its own here"
    raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only("assign the result to a name of this file"))
