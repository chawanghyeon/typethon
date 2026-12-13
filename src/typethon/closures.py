import ast
from collections.abc import Callable, Container
from dataclasses import dataclass, field

from typethon.astutil import Comprehension
from typethon.codes import Code
from typethon.errors import error_at, help_only
from typethon.program import LAMBDA, FunctionValue, NestedDef, nested, shown_name
from typethon.syntax import loaded

COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)


@dataclass(eq=False)
class Scope:
    node: ast.FunctionDef | ast.Lambda
    name: str
    parent: "Scope | None"
    context: tuple["Binder", ...] = ()
    params: set[str] = field(default_factory=set)
    stored: set[str] = field(default_factory=set)
    defs: dict[str, "Scope"] = field(default_factory=dict)
    children: list["Scope"] = field(default_factory=list)
    uses: list[tuple[ast.Name, tuple["Binder", ...]]] = field(default_factory=list)
    needs: set[tuple[str, "Scope | Binder"]] = field(default_factory=set)

    def binds(self, name: str) -> bool:
        return name in self.params or name in self.stored

    def captures(self) -> list[str]:
        return sorted(name for name, _ in self.needs)


@dataclass(eq=False)
class Binder:
    owner: Scope
    names: set[str]


Bound = Scope | Binder


@dataclass(frozen=True)
class Found:
    target: Bound
    function: bool


@dataclass
class Lifted:
    node: ast.FunctionDef
    captures: int
    lam: bool


@dataclass
class Nest:
    fresh: Callable[[], str]
    scopes: dict[ast.AST, Scope] = field(default_factory=dict)
    binders: dict[ast.AST, Binder] = field(default_factory=dict)


def owner(b: Bound) -> Scope:
    return b if isinstance(b, Scope) else b.owner


def comprehension_targets(e: Comprehension) -> set[str]:
    return {n.id for g in e.generators for n in ast.walk(g.target) if isinstance(n, ast.Name)}


def lookup(scope: Scope, name: str, context: tuple[Binder, ...]) -> Found | None:
    current: Scope | None = scope
    while current is not None:
        binder = next((b for b in reversed(context) if name in b.names), None)
        if binder is not None:
            return Found(binder, False)
        if current.binds(name):
            return Found(current, False)
        if name in current.defs:
            return Found(current.defs[name], True)
        context, current = current.context, current.parent
    return None


class Collector:
    def __init__(self, scope: Scope, nest: Nest) -> None:
        self.scope = scope
        self.nest = nest
        self.context: list[Binder] = []

    def visit(self, node: ast.AST) -> None:
        if isinstance(node, ast.FunctionDef):
            self.define(node)
        elif isinstance(node, ast.Lambda):
            self.child(node, nested(self.scope.name, f"{LAMBDA}{self.nest.fresh()}"))
        elif isinstance(node, COMPREHENSIONS):
            self.comprehension(node)
        elif isinstance(node, ast.Name):
            self.name(node)
        else:
            if isinstance(node, ast.ExceptHandler) and node.name is not None:
                self.scope.stored.add(node.name)
            for child in ast.iter_child_nodes(node):
                self.visit(child)

    def name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            self.scope.uses.append((node, tuple(self.context)))
        elif not any(node.id in b.names for b in self.context):
            self.scope.stored.add(node.id)

    def comprehension(self, node: Comprehension) -> None:
        self.visit(node.generators[0].iter)
        binder = self.nest.binders[node] = Binder(self.scope, comprehension_targets(node))
        self.context.append(binder)
        for k, g in enumerate(node.generators):
            for part in [*([g.iter] if k else []), *g.ifs]:
                self.visit(part)
        for part in [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]:
            self.visit(part)
        self.context.pop()

    def define(self, node: ast.FunctionDef) -> None:
        if node.name in self.scope.defs:
            raise error_at(
                node,
                Code.NAME_CONFLICT,
                f"`{node.name}` is defined twice in `{shown_name(self.scope.name)}`",
                help_only("give each nested function its own name"),
            )
        self.scope.defs[node.name] = self.child(node, nested(self.scope.name, node.name))

    def child(self, node: ast.FunctionDef | ast.Lambda, name: str) -> Scope:
        scope = self.nest.scopes[node] = Scope(node, name, self.scope, tuple(self.context))
        self.scope.children.append(scope)
        collect(scope, self.nest)
        return scope


def body_of(node: ast.FunctionDef | ast.Lambda) -> list[ast.AST]:
    return list(node.body) if isinstance(node, ast.FunctionDef) else [node.body]


def collect(scope: Scope, nest: Nest) -> None:
    a = scope.node.args
    scope.params = {arg.arg for arg in [*a.args, *a.kwonlyargs, *([a.vararg] if a.vararg else [])]}
    collector = Collector(scope, nest)
    for part in body_of(scope.node):
        collector.visit(part)
    for name, inner in scope.defs.items():
        if scope.binds(name):
            raise error_at(
                inner.node,
                Code.NAME_CONFLICT,
                f"`{name}` names both a nested function and a variable of `{shown_name(scope.name)}`",
                help_only("rename one"),
            )


def scopes_of(root: Scope) -> list[Scope]:
    return [root, *(s for child in root.children for s in scopes_of(child))]


def needed(scope: Scope) -> set[tuple[str, Bound]]:
    out: set[tuple[str, Bound]] = set()
    for node, context in scope.uses:
        found = lookup(scope, node.id, context)
        if found is not None and found.function:
            assert isinstance(found.target, Scope)
            out |= found.target.needs
        elif found is not None:
            out.add((node.id, found.target))
    for child in scope.children:
        out |= child.needs
    return {(n, b) for n, b in out if owner(b) is not scope}


def solve(root: Scope) -> None:
    inner = scopes_of(root)[1:]
    changed = True
    while changed:
        changed = False
        for scope in inner:
            needs = needed(scope)
            if not needs <= scope.needs:
                scope.needs |= needs
                changed = True


class Rewriter(ast.NodeTransformer):
    def __init__(self, scope: Scope, nest: Nest, functions: Container[str]) -> None:
        self.scope = scope
        self.nest = nest
        self.functions = functions
        self.context: list[Binder] = []

    def captured(self, inner: Scope, site: ast.AST) -> list[ast.expr]:
        for name, binder in inner.needs:
            found = lookup(self.scope, name, tuple(self.context))
            if found is None or found.target is not binder:
                raise error_at(
                    site,
                    Code.NAME_CONFLICT,
                    f"`{shown_name(inner.name)}` uses the `{name}` of `{shown_name(owner(binder).name)}`, "
                    f"but `{name}` here is another variable",
                    help_only(f"rename one of the variables named `{name}`"),
                )
        return [loaded(name, site) for name in inner.captures()]

    def function(self, node: ast.Name) -> Scope | None:
        found = lookup(self.scope, node.id, tuple(self.context))
        if found is None or not found.function:
            return None
        assert isinstance(found.target, Scope)
        return found.target

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if not isinstance(node.ctx, ast.Load):
            return node
        inner = self.function(node)
        if inner is not None:
            return FunctionValue(inner.name, self.captured(inner, node), node, node.id)
        if lookup(self.scope, node.id, tuple(self.context)) is None and node.id in self.functions:
            return FunctionValue(node.id, [], node, node.id)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        inner = self.function(node.func) if isinstance(node.func, ast.Name) else None
        captures: list[ast.expr] = []
        if inner is not None:
            captures = self.captured(inner, node.func)
            node.func = loaded(inner.name, node.func)
        elif not isinstance(node.func, ast.Name):
            node.func = self.visit(node.func)
        node.args = [*captures, *(self.visit(a) for a in node.args)]
        node.keywords = [self.visit(k) for k in node.keywords]
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.expr:
        inner = self.nest.scopes[node]
        return FunctionValue(inner.name, self.captured(inner, node), node, ast.unparse(node))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        inner = self.nest.scopes[node]
        return NestedDef(FunctionValue(inner.name, self.captured(inner, node), node, node.name))

    def comprehension(self, node: Comprehension) -> ast.expr:
        first = node.generators[0]
        first.iter = self.visit(first.iter)
        self.context.append(self.nest.binders[node])
        for k, g in enumerate(node.generators):
            g.iter = self.visit(g.iter) if k else g.iter
            g.ifs = [self.visit(i) for i in g.ifs]
        if isinstance(node, ast.DictComp):
            node.key, node.value = self.visit(node.key), self.visit(node.value)
        else:
            node.elt = self.visit(node.elt)
        self.context.pop()
        return node

    visit_ListComp = comprehension
    visit_SetComp = comprehension
    visit_GeneratorExp = comprehension
    visit_DictComp = comprehension


def template() -> ast.FunctionDef:
    node = ast.parse("def f():\n    pass").body[0]
    assert isinstance(node, ast.FunctionDef)
    return node


def lifted_node(scope: Scope, body: list[ast.stmt]) -> ast.FunctionDef:
    source = scope.node
    node = source if isinstance(source, ast.FunctionDef) else template()
    params = [ast.copy_location(ast.arg(name), source) for name in scope.captures()]
    args = source.args
    node.args = ast.arguments(
        posonlyargs=args.posonlyargs,
        args=[*params, *args.args],
        vararg=args.vararg,
        kwonlyargs=args.kwonlyargs,
        kw_defaults=args.kw_defaults,
        kwarg=args.kwarg,
        defaults=args.defaults,
    )
    node.name, node.body = scope.name, body
    if isinstance(source, ast.Lambda):
        node.returns, node.decorator_list = None, []
        ast.copy_location(node, source)
    return node


def rewritten(scope: Scope, nest: Nest, functions: Container[str]) -> list[ast.stmt]:
    rewriter = Rewriter(scope, nest, functions)
    if isinstance(scope.node, ast.Lambda):
        value = rewriter.visit(scope.node.body)
        return [ast.copy_location(ast.Return(value), scope.node.body)]
    return [rewriter.visit(s) for s in scope.node.body]


def lift_closures(
    func: ast.FunctionDef, name: str, fresh: Callable[[], str], functions: Container[str], lifted: dict[str, Lifted]
) -> None:
    nest = Nest(fresh)
    root = Scope(func, name, None)
    collect(root, nest)
    if not root.children and not any(n.id in functions for n, _ in root.uses):
        return
    solve(root)
    bodies = {s.name: rewritten(s, nest, functions) for s in scopes_of(root)}
    func.body = bodies.pop(name)
    for scope in scopes_of(root)[1:]:
        node = lifted_node(scope, bodies[scope.name])
        lifted[scope.name] = Lifted(node, len(scope.needs), isinstance(scope.node, ast.Lambda))
