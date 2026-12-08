import ast
import copy
from collections.abc import Callable, Container
from dataclasses import dataclass

from typethon.errors import error_at
from typethon.syntax import loaded, named

KEYED = ("sorted", "min", "max")
NOT_A_KEY = "`key` takes a lambda or the name of a function"
IMPURE = (ast.Call, ast.NamedExpr, ast.Lambda, ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)
LOOP_ONLY = ("range", "enumerate", "zip", "reversed")
DICT_VIEWS = ("items", "keys", "values")
CONSUMERS = ("sorted", "set", "sum", "min", "max", "any", "all")


@dataclass
class Keyed:
    keys: ast.ListComp
    hidden: tuple[str, ast.expr] | None


def keyed_name(node: ast.Call, callables: Container[str]) -> str | None:
    f = node.func
    if isinstance(f, ast.Name) and f.id in KEYED:
        return f.id
    if not isinstance(f, ast.Attribute) or f.attr != "sort":
        return None
    key = next((kw.value for kw in node.keywords if kw.arg == "key"), None)
    function = isinstance(key, ast.Lambda) or named(key, callables)
    return "sort" if function else None


def key_function(key: ast.expr, fresh: Callable[[], str]) -> tuple[str, ast.expr]:
    if isinstance(key, ast.Lambda):
        a = key.args
        if len(a.args) != 1 or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults:
            raise error_at(key, "a key lambda takes exactly one parameter")
        return a.args[0].arg, key.body
    if not isinstance(key, ast.Name):
        raise error_at(key, NOT_A_KEY)
    param = f"$k{fresh()}"
    call = ast.Call(func=key, args=[loaded(param, key)], keywords=[])
    return param, ast.copy_location(call, key)


def impure(e: ast.expr) -> bool:
    return any(isinstance(n, IMPURE) for n in ast.walk(e))


def simple_root(e: ast.expr) -> ast.Name | None:
    if isinstance(e, ast.Name):
        return e
    if isinstance(e, ast.Attribute) or (isinstance(e, ast.Subscript) and not impure(e.slice)):
        return simple_root(e.value)
    return None


def sorted_root(receiver: ast.expr, param: str, body: ast.expr) -> None:
    root = simple_root(receiver)
    if root is None:
        raise error_at(receiver, "`sort` with a key sorts a variable, a field or a list element")
    for n in ast.walk(body):
        if isinstance(n, ast.Name) and n.id == root.id != param:
            raise error_at(n, f"the key reads `{n.id}`, which CPython empties while `sort` runs; use `sorted`")


def loop_only(e: ast.expr) -> bool:
    if not isinstance(e, ast.Call):
        return False
    if isinstance(e.func, ast.Attribute):
        return e.func.attr in DICT_VIEWS and not e.args
    return named(e.func, LOOP_ONLY)


def width(e: ast.expr) -> int:
    if not isinstance(e, ast.Call):
        return 1
    if named(e.func, ("zip",)):
        return len(e.args)
    pairs = named(e.func, ("enumerate",)) or (isinstance(e.func, ast.Attribute) and e.func.attr == "items")
    return 2 if pairs and loop_only(e) else 1


def bound_names(source: ast.expr, count: int, fresh: Callable[[], str]) -> tuple[ast.comprehension, list[ast.expr]]:
    names = [f"$v{fresh()}" for _ in range(count)]
    stored: list[ast.expr] = [ast.copy_location(ast.Name(n, ast.Store()), source) for n in names]
    target = stored[0] if count == 1 else ast.copy_location(ast.Tuple(stored, ast.Store()), source)
    return ast.comprehension(target, source, [], 0), [loaded(n, source) for n in names]


def items_of(source: ast.expr, fresh: Callable[[], str]) -> ast.ListComp:
    generator, loads = bound_names(source, width(source), fresh)
    elt = loads[0] if len(loads) == 1 else ast.copy_location(ast.Tuple(loads, ast.Load()), source)
    return ast.copy_location(ast.ListComp(elt, [generator]), source)


def entries_of(source: ast.expr, fresh: Callable[[], str]) -> ast.DictComp:
    if isinstance(source, ast.GeneratorExp) and isinstance(source.elt, ast.Tuple) and len(source.elt.elts) == 2:
        return ast.DictComp(*source.elt.elts, source.generators)
    generator, (key, value) = bound_names(source, 2, fresh)
    return ast.DictComp(key, value, [generator])


class IterableRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], listed: dict[ast.expr, str]) -> None:
        self.fresh = fresh
        self.listed = listed

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if named(node.func, ("list",)) and len(node.args) == 1 and not node.keywords:
            arg = node.args[0]
            if isinstance(arg, ast.GeneratorExp):
                return ast.copy_location(ast.ListComp(arg.elt, arg.generators), node)
            comp = ast.copy_location(items_of(arg, self.fresh), node)
            self.listed[comp] = ast.unparse(node)
            return comp
        if named(node.func, ("dict",)) and len(node.args) == 1 and not node.keywords:
            comp = ast.copy_location(entries_of(node.args[0], self.fresh), node)
            self.listed[comp] = ast.unparse(node)
            return comp
        if named(node.func, CONSUMERS) and node.args and loop_only(node.args[0]):
            node.args[0] = items_of(node.args[0], self.fresh)
        return node


class KeyRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], keyed: dict[ast.Call, Keyed], callables: Container[str]) -> None:
        self.fresh = fresh
        self.keyed = keyed
        self.callables = callables

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        name = keyed_name(node, self.callables)
        key = next((kw for kw in node.keywords if kw.arg == "key"), None)
        if name is None or key is None:
            return node
        param, body = key_function(key.value, self.fresh)
        hidden = None
        if isinstance(node.func, ast.Attribute):
            sorted_root(node.func.value, param, body)
            items = copy.deepcopy(node.func.value)
        elif len(node.args) != 1:
            raise error_at(node, f"`{name}` with a key takes one list")
        elif name != "sorted" and simple_root(node.args[0]) is not None:
            items = copy.deepcopy(node.args[0])
        else:
            hidden = (f"$s{self.fresh()}", node.args[0])
            items = loaded(hidden[0], node.args[0])
        target = ast.copy_location(ast.Name(param, ast.Store()), key.value)
        keys = ast.ListComp(elt=body, generators=[ast.comprehension(target, items, [], 0)])
        key.value = ast.copy_location(keys, key.value)
        self.keyed[node] = Keyed(keys, hidden)
        if name == "sort" or hidden is not None:
            return node
        source, node.args = node.args[0], []
        return ast.copy_location(ast.Subscript(value=source, slice=node, ctx=ast.Load()), node)
