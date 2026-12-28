import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.resolve.project_rename import Binding, Unit, given_elsewhere
from typethon.syntax.annotation_parts import immutable
from typethon.syntax.expressions import is_literal, is_none, named
from typethon.syntax.names import is_store
from typethon.syntax.scopes import Function, Scope, holder, scope_table, scopes_in
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import own_nodes, walk

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
CHANGED_IN_PLACE = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)


def kept_objects(tree: ast.Module) -> set[str]:
    return {assigned_name(s) or "" for s in tree.body if isinstance(assigned_value(s), CHANGED_IN_PLACE)}


def stored_names(node: ast.AST, kept: set[str]) -> set[str]:
    inner = own_nodes(node)
    added = {id(n.target) for n in inner if isinstance(n, ast.AugAssign) and named(n.target, kept)}
    looped = {id(n) for loop in inner if isinstance(loop, ast.comprehension) for n in walk(loop.target)}
    return {n.id for n in inner if is_store(n) and id(n) not in added | looped}


def rebound_names(tree: ast.Module) -> dict[str, str]:
    kept, found = kept_objects(tree), dict[str, str]()
    for func in walk(tree):
        if isinstance(func, FUNCTIONS):
            declared = {name for n in own_nodes(func) if isinstance(n, ast.Global) for name in n.names}
            found = dict.fromkeys(declared & stored_names(func, kept), func.name) | found if declared else found
    return found


def is_plain(s: ast.stmt) -> bool:
    if isinstance(s, ast.AnnAssign):
        return immutable(s.annotation)
    value = assigned_value(s)
    return value is not None and is_literal(value) and not is_none(value)


def is_changing(home: Scope, name: str, rebound: set[str]) -> bool:
    if isinstance(home.node, ast.Module):
        return name in rebound
    return isinstance(home.node, Function) and len(home.sites[name]) > 1


def changing_reads(tree: ast.Module) -> set[ast.AST]:
    plain = {assigned_name(s) or "" for s in tree.body if is_plain(s)}
    rebound, found = plain & rebound_names(tree).keys(), set[ast.AST]()
    for scope in scopes_in(scope_table(tree)):
        homes = [(read, holder(scope, read.id)) for read in scope.reads]
        found |= {n for n, home in homes if home is not None and is_changing(home, n.id, rebound)}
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


def taken_over(unit: Unit, node: ast.AST, units: dict[str, Unit]) -> dict[str, Binding]:
    found: dict[str, Binding] = {}
    for name in sorted(stored_names(node, set())):
        bound = unit.namespace.get(name, Binding(unit.key))
        if bound.name is None or bound.typing_only or bound.module == unit.key:
            continue
        kept = {name} if bound.name in kept_objects(units[bound.module].tree) else set[str]()
        if name in stored_names(node, kept):
            found[name] = bound
    return found


def keep_as_imported(unit: Unit, node: ast.stmt, units: dict[str, Unit]) -> None:
    top = ast.Module([node], [])
    for name in taken_over(unit, top, units):
        stores = [n for n in own_nodes(top) if isinstance(n, ast.Assign | ast.AugAssign)]
        at = next((n for n in stores if name in stored_names(ast.Module([n], []), set())), node)
        message = f"`{name}` is imported, and CPython would give this file a `{name}` of its own here"
        raise error_at(at, Code.UNSUPPORTED_SYNTAX, message, help_only("assign the result to a name of this file"))


def keep_stated(unit: Unit, func: ast.AST, units: dict[str, Unit]) -> None:
    stated = {name: n for n in own_nodes(func) if isinstance(n, ast.Global) for name in n.names}
    for name, bound in taken_over(unit, func, units).items() if stated else ():
        if name in stated:
            raise given_elsewhere(stated[name], bound.name or name, units[bound.module])
