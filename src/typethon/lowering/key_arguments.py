import ast
from collections.abc import Callable, Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.unpacking import simple_root
from typethon.middle.library import Twins
from typethon.middle.program import Keyed
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, method_call, sole_argument
from typethon.syntax.expressions import is_literal, is_none, named, same_expression
from typethon.syntax.names import free_attribute
from typethon.syntax.new_nodes import called, indexed, loaded, store_name
from typethon.syntax.walk import Transformer, copied, walk

EXTREMES = ("min", "max")
KEYED = ("sorted", *EXTREMES)
ITERATORS = ("map", "filter", "zip", "enumerate", "reversed", "range", "set")


NOT_A_KEY = "`key` takes a lambda, the name of a function or a method"


METHOD_OWNERS = ("str", "bytes", "int", "float", "list", "dict", "set", "tuple")


def keyed_name(node: ast.Call, callables: Container[str]) -> str | None:
    f = node.func
    if isinstance(f, ast.Name) and f.id in KEYED:
        return f.id
    if not isinstance(f, ast.Attribute) or f.attr != "sort":
        return None
    key = keyword_of(node, "key")
    function = key is not None and (isinstance(key.value, ast.Lambda | ast.Attribute) or named(key.value, callables))
    return "sort" if function else None


def key_function(key: ast.expr, fresh: Callable[[], str]) -> tuple[str, ast.expr]:
    if isinstance(key, ast.Lambda):
        a = key.args
        if len(a.args) != 1 or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults:
            raise error_at(key, Code.INVALID_ARGUMENTS, "a key lambda takes exactly one parameter")
        return a.args[0].arg, key.body
    if not isinstance(key, ast.Name | ast.Attribute):
        raise error_at(key, Code.INVALID_ARGUMENT_TYPE, NOT_A_KEY)
    param = f"$k{fresh()}"
    if isinstance(key, ast.Attribute) and named(key.value, METHOD_OWNERS):
        method = placed(ast.Attribute(loaded(param, key), key.attr, ast.Load()), key)
        return param, placed(ast.Call(func=method, args=[], keywords=[]), key)
    call = ast.Call(func=key, args=[loaded(param, key)], keywords=[])
    return param, placed(call, key)


def keyword_of(node: ast.Call, name: str) -> ast.keyword | None:
    return next((kw for kw in node.keywords if kw.arg == name), None)


def read_late(e: ast.expr) -> bool:
    return isinstance(e, ast.Name) or is_literal(e) or (isinstance(e, ast.Tuple) and all(map(read_late, e.elts)))


def default_of(node: ast.Call, name: str) -> ast.expr | None:
    kw = keyword_of(node, "default")
    if kw is None or name not in EXTREMES or (keyword_of(node, "key") is None and not is_none(kw.value)):
        return None
    if len(node.args) != 1 or not read_late(kw.value):
        raise error_at(
            kw.value,
            Code.INVALID_ARGUMENTS,
            f"`{name}` with a key and a default takes one list, and a constant or a name as the default, because the "
            "default is only read for an empty list",
        )
    node.keywords.remove(kw)
    return kw.value


def gathers(source: ast.expr) -> bool:
    return isinstance(source, ast.ListComp | ast.GeneratorExp) and isinstance(source.elt, ast.Name | ast.Attribute)


def listed_items(source: ast.expr) -> ast.expr:
    if isinstance(source, ast.GeneratorExp):
        return placed(ast.ListComp(source.elt, source.generators), source)
    method = method_call(source)
    viewed = method is not None and method[1].attr in ("keys", "values", "items")
    return called("list", [source], source) if viewed or called_name(source) in ITERATORS else source


def read_apart(e: ast.Attribute, receiver: ast.expr) -> bool:
    if not isinstance(receiver, ast.Attribute | ast.Subscript):
        return False
    beside = isinstance(receiver, ast.Attribute) and receiver.attr != e.attr
    return (beside and same_expression(receiver.value, e.value)) or read_apart(e, receiver.value)


def sorted_root(receiver: ast.expr, param: str, body: ast.expr, getters: Container[str]) -> None:
    root = simple_root(receiver, ())
    if root is None:
        raise error_at(receiver, Code.INVALID_CALL, "`sort` with a key sorts a variable, a field or a list element")
    methods = {n.func for n in walk(body) if isinstance(n, ast.Call)}
    fields = [n for n in walk(body) if free_attribute(n, getters) and n not in methods and read_apart(n, receiver)]
    apart = {part for field in fields for part in walk(field)}
    for n in walk(body):
        if isinstance(n, ast.Name) and n.id == root.id != param and n not in apart:
            raise error_at(
                n,
                Code.BORROW_CONFLICT,
                f"the key reads `{n.id}`, which CPython empties while `sort` runs",
                help_only("use `sorted`"),
            )


def bound_to(key: ast.expr, body: ast.expr) -> list[tuple[ast.expr, ...]]:
    part = body.func if isinstance(body, ast.Call) else body
    written = isinstance(key, ast.Lambda) or not isinstance(part, ast.Attribute | ast.Subscript)
    return [] if written else [(part.value,)]


class KeyRewriter(Transformer):
    def __init__(
        self,
        fresh: Callable[[], str],
        keyed: dict[ast.Call, Keyed],
        twins: Twins,
        callables: Container[str],
        getters: Container[str],
    ) -> None:
        self.fresh = fresh
        self.twins = twins
        self.getters = getters
        self.keyed = keyed
        self.callables = callables

    def entry_key(self, node: ast.Call, key: ast.expr) -> tuple[str, ast.expr] | None:
        entries = sole_argument(node, alone=False)
        if entries is None or not isinstance(key, ast.Attribute) or key.attr != "get":
            return None
        if not same_expression(key.value, entries):
            return None
        param = f"$k{self.fresh()}"
        return param, indexed(entries, loaded(param, key), key)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        name = keyed_name(node, self.callables)
        if name is None:
            return node
        default = default_of(node, name)
        return self.picked(node, name) if default is None else self.or_default(node, name, default)

    def or_default(self, node: ast.Call, name: str, default: ast.expr) -> ast.expr:
        source, apart = node.args[0], simple_root(node.args[0], self.getters) is None
        counted = copied(source)
        if apart:
            held = f"$s{self.fresh()}"
            counted = placed(ast.NamedExpr(store_name(held, source), listed_items(source)), source)
            node.args = [loaded(held, source)]
        chosen = self.picked(node, name, apart and not gathers(source))
        count = called("len", [counted], node)
        if not apart:
            same, *bound = self.twins.pop(chosen, [(source,)])
            self.twins[count] = [(counted, *same), *bound]
        empty = placed(ast.Compare(left=count, ops=[ast.Eq()], comparators=[placed(ast.Constant(0), node)]), node)
        return placed(ast.IfExp(test=empty, body=default, orelse=chosen), node)

    def picked(self, node: ast.Call, name: str, apart: bool = False) -> ast.expr:
        key = keyword_of(node, "key")
        if key is None:
            return node
        if name in ("min", "max") and len(node.args) > 1 and not any(isinstance(a, ast.Starred) for a in node.args):
            node.args = [placed(ast.List(node.args, ast.Load()), node)]
        param, body = self.entry_key(node, key.value) or key_function(key.value, self.fresh)
        bound, hidden = bound_to(key.value, body), None
        if isinstance(node.func, ast.Attribute):
            sorted_root(node.func.value, param, body, self.getters)
            items = copied(node.func.value)
            bound.insert(0, (node.func.value, items))
        elif len(node.args) != 1:
            raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` with a key takes one list")
        elif name != "sorted" and not apart and simple_root(node.args[0], self.getters) is not None:
            items = copied(node.args[0])
        else:
            given = node.args[0]
            hidden = (f"$s{self.fresh()}", listed_items(given) if isinstance(given, ast.GeneratorExp) else given)
            items = loaded(hidden[0], given)
        target = store_name(param, key.value)
        keys = ast.ListComp(elt=body, generators=[ast.comprehension(target, items, [], 0)])
        key.value = placed(keys, key.value)
        self.keyed[node] = Keyed(keys, hidden)
        if name == "sort" or hidden is not None:
            self.twins[node] = bound
            return node
        source, node.args = node.args[0], []
        found = placed(ast.Subscript(value=source, slice=node, ctx=ast.Load()), node)
        self.twins[found] = [(source, items), *bound]
        return found
