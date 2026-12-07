import ast
import copy
from collections.abc import Callable, Container, Iterable
from dataclasses import dataclass

from typethon.errors import error_at
from typethon.syntax import Comprehension, Constant, constant, is_store, loaded, named

KEYED = ("sorted", "min", "max")
NOT_A_KEY = "`key` takes a lambda or the name of a function"
IMPURE = (ast.Call, ast.NamedExpr, ast.Lambda, ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)


@dataclass
class Keyed:
    keys: ast.ListComp
    hidden: tuple[str, ast.expr] | None


class Bindings:
    def __init__(self) -> None:
        self.keys: dict[ast.Name, str] = {}
        self.handlers: dict[ast.ExceptHandler, str] = {}
        self.keyed: dict[ast.Call, Keyed] = {}

    def key(self, n: ast.Name) -> str:
        return self.keys.get(n, n.id)

    def names_in(self, roots: Iterable[ast.AST], wanted: Container[str]) -> list[ast.Name]:
        return [n for root in roots for n in ast.walk(root) if isinstance(n, ast.Name) and self.key(n) in wanted]

    def targets(self, target: ast.expr) -> set[str]:
        return {self.key(n) for n in ast.walk(target) if isinstance(n, ast.Name)}


class Resolver:
    def __init__(self, fresh: Callable[[], str], bindings: Bindings, split: dict[ast.For, set[str]]) -> None:
        self.fresh = fresh
        self.bindings = bindings
        self.split = split
        self.ribs: list[dict[str, str]] = []
        self.bound: set[str] = set()
        self.caught: set[str] = set()
        self.reads: list[ast.Name] = []

    def visit(self, node: ast.AST) -> None:
        getattr(self, f"scope_{type(node).__name__}", self.generic)(node)

    def visit_all(self, nodes: Iterable[ast.AST]) -> None:
        for node in nodes:
            self.visit(node)

    def generic(self, node: ast.AST) -> None:
        self.visit_all(ast.iter_child_nodes(node))

    def scope_Name(self, n: ast.Name) -> None:
        key = next((rib[n.id] for rib in reversed(self.ribs) if n.id in rib), None)
        if key is not None:
            self.bindings.keys[n] = key
        elif is_store(n):
            self.bound.add(n.id)
        else:
            self.reads.append(n)

    def bind(self, target: ast.expr, rib: dict[str, str]) -> None:
        for n in ast.walk(target):
            if isinstance(n, ast.Name):
                rib[n.id] = n.id + self.fresh()
        self.visit(target)

    def scope_ListComp(self, e: Comprehension) -> None:
        gens = e.generators
        self.visit(gens[0].iter)
        rib: dict[str, str] = {}
        self.ribs.append(rib)
        for k, g in enumerate(gens):
            if k:
                self.visit(g.iter)
            self.bind(g.target, rib)
            self.visit_all(g.ifs)
        self.visit(e.elt)
        self.ribs.pop()

    scope_GeneratorExp = scope_ListComp
    scope_SetComp = scope_ListComp

    def scope_For(self, s: ast.For) -> None:
        self.visit(s.iter)
        rib = {name: name + self.fresh() for name in sorted(self.split.get(s, ()))}
        self.ribs.append(rib)
        self.visit_all([s.target, *s.body])
        self.ribs.pop()
        self.visit_all(s.orelse)

    def scope_ExceptHandler(self, h: ast.ExceptHandler) -> None:
        self.visit_all([] if h.type is None else [h.type])
        rib = {}
        if h.name is not None:
            rib[h.name] = self.bindings.handlers[h] = h.name + self.fresh()
            self.caught.add(h.name)
        self.ribs.append(rib)
        self.visit_all(h.body)
        self.ribs.pop()


def bound_inside(loop: ast.For, name: str, bindings: Bindings) -> list[ast.Name]:
    return bindings.names_in([loop.target, *loop.body], {name})


def separable(func: ast.FunctionDef, name: str, loops: list[ast.For], bindings: Bindings) -> bool:
    covered = {id(n) for loop in loops for n in bound_inside(loop, name, bindings)}
    every = {id(n) for n in bindings.names_in([func], {name})}
    nested = any(inner is not outer and inner in ast.walk(outer) for outer in loops for inner in loops)
    return len(loops) > 1 and covered == every and not nested


def parameters(func: ast.FunctionDef) -> set[str]:
    return {a.arg for a in [*func.args.posonlyargs, *func.args.args, *func.args.kwonlyargs]}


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


def simple_place(e: ast.expr) -> bool:
    if isinstance(e, ast.Name):
        return True
    if isinstance(e, ast.Attribute):
        return simple_place(e.value)
    if isinstance(e, ast.Subscript):
        return not impure(e.slice) and simple_place(e.value)
    return False


def sorted_root(receiver: ast.expr, param: str, body: ast.expr) -> None:
    root = receiver
    while isinstance(root, ast.Attribute | ast.Subscript):
        root = root.value
    if not isinstance(root, ast.Name) or not simple_place(receiver):
        raise error_at(receiver, "`sort` with a key sorts a variable, a field or a list element")
    for n in ast.walk(body):
        if isinstance(n, ast.Name) and n.id == root.id != param:
            raise error_at(n, f"the key reads `{n.id}`, which CPython empties while `sort` runs; use `sorted`")


class KeyRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], bindings: Bindings, callables: Container[str]) -> None:
        self.fresh = fresh
        self.bindings = bindings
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
        elif name != "sorted" and simple_place(node.args[0]):
            items = copy.deepcopy(node.args[0])
        else:
            hidden = (f"$s{self.fresh()}", node.args[0])
            items = loaded(hidden[0], node.args[0])
        target = ast.copy_location(ast.Name(param, ast.Store()), key.value)
        keys = ast.ListComp(elt=body, generators=[ast.comprehension(target, items, [], 0)])
        key.value = ast.copy_location(keys, key.value)
        self.bindings.keyed[node] = Keyed(keys, hidden)
        if name == "sort" or hidden is not None:
            return node
        source, node.args = node.args[0], []
        return ast.copy_location(ast.Subscript(value=source, slice=node, ctx=ast.Load()), node)


def resolve_scopes(
    func: ast.FunctionDef, fresh: Callable[[], str], bindings: Bindings, callables: Container[str]
) -> None:
    KeyRewriter(fresh, bindings, callables).visit(func)
    probe = Resolver(fresh, Bindings(), {})
    probe.visit_all(func.body)
    resolver = Resolver(fresh, bindings, loop_splits(func, probe.bindings))
    resolver.visit_all(func.body)
    outside = parameters(func) | resolver.bound
    for n in resolver.reads:
        if n.id in resolver.caught and n.id not in outside:
            raise error_at(n, f"the caught exception `{n.id}` exists only inside its `except` block")


def loop_splits(func: ast.FunctionDef, bindings: Bindings) -> dict[ast.For, set[str]]:
    loops = [n for n in ast.walk(func) if isinstance(n, ast.For)]
    split: dict[ast.For, set[str]] = {}
    for name in sorted({x for loop in loops for x in bindings.targets(loop.target)} - parameters(func)):
        own = [loop for loop in loops if name in bindings.targets(loop.target)]
        if separable(func, name, own, bindings):
            for loop in own:
                split.setdefault(loop, set()).add(name)
    return split


class ConstantInliner(ast.NodeTransformer):
    def __init__(self, constants: dict[str, ast.expr], local: frozenset[str]) -> None:
        self.constants = constants
        self.local = local

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if isinstance(node.ctx, ast.Load) and node.id in self.constants and node.id not in self.local:
            return ast.copy_location(copy.deepcopy(self.constants[node.id]), node)
        return node

    def visit_ListComp(self, node: Comprehension) -> ast.expr:
        gens = node.generators
        gens[0].iter = self.visit(gens[0].iter)
        bound = {n.id for g in gens for n in ast.walk(g.target) if isinstance(n, ast.Name)}
        inner = ConstantInliner(self.constants, self.local | bound)
        for g in gens[1:]:
            g.iter = inner.visit(g.iter)
        for g in gens:
            g.ifs = [inner.visit(c) for c in g.ifs]
        node.elt = inner.visit(node.elt)
        return node

    visit_GeneratorExp = visit_ListComp
    visit_SetComp = visit_ListComp

    def visit_Lambda(self, node: ast.Lambda) -> ast.expr:
        self.generic_visit(node.args)
        bound = {a.arg for a in ast.walk(node.args) if isinstance(a, ast.arg)}
        node.body = ConstantInliner(self.constants, self.local | bound).visit(node.body)
        return node


def inline_value(e: ast.expr, constants: dict[str, ast.expr]) -> ast.expr:
    return ConstantInliner(constants, frozenset()).visit(e)


def resolve_constants(values: dict[str, ast.expr]) -> dict[str, ast.expr]:
    resolved: dict[str, ast.expr] = {}
    for name, value in values.items():
        resolved[name] = inline_value(copy.deepcopy(value), resolved)
    return resolved


def local_names(func: ast.FunctionDef) -> set[str]:
    stored = {n.id for n in ast.walk(func) if is_store(n)}
    return parameters(func) | stored


def scope_names(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.iter_child_nodes(node):
        if isinstance(child, Comprehension):
            names |= scope_names(child.generators[0].iter)
        elif is_store(child):
            names.add(child.id)
        elif isinstance(child, ast.ExceptHandler) and child.name is not None:
            names |= {child.name, *scope_names(child)}
        else:
            names |= scope_names(child)
    return names


def inline_constants(func: ast.FunctionDef, constants: dict[str, ast.expr]) -> None:
    inliner = ConstantInliner(constants, frozenset(parameters(func) | scope_names(func)))
    func.body = [inliner.visit(s) for s in func.body]


def defined_before(values: dict[str, ast.expr], declared: dict[str, Constant], node: ast.stmt) -> dict[str, ast.expr]:
    return {name: value for name, value in values.items() if declared[name].value.lineno < node.lineno}


def inline_defaults(func: ast.FunctionDef, scope: dict[str, ast.expr]) -> None:
    func.args.defaults = [inline_value(d, scope) for d in func.args.defaults]


def inline_class_body(cls: ast.ClassDef, scope: dict[str, ast.expr], constants: dict[str, ast.expr]) -> None:
    for item in cls.body:
        if isinstance(item, ast.FunctionDef):
            inline_defaults(item, scope)
            inline_constants(item, constants)
        elif isinstance(item, ast.AnnAssign) and (named := constant(item)) is not None:
            item.value = scope[named[0]] = inline_value(named[1].value, scope)
