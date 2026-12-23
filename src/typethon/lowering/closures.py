import ast
from collections.abc import Callable, Container
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.program import LAMBDA, FunctionValue, NestedDef, nested, shown_name
from typethon.syntax.astutil import (
    Comprehension,
    ComprehensionScopes,
    comprehension_items,
    comprehension_targets,
    every_arg,
    loaded,
    order_of,
    placed,
    source_text,
)
from typethon.syntax.walk import children

COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)


@dataclass(eq=False)
class Scope:
    node: ast.FunctionDef | ast.Lambda
    name: str
    parent: "Scope | None"
    context: tuple["Binder", ...] = ()
    params: set[str] = field(default_factory=set)
    stored: set[str] = field(default_factory=set)
    stores: dict[str, int] = field(default_factory=dict)
    looped: set[str] = field(default_factory=set)
    defs: dict[str, "Scope"] = field(default_factory=dict)
    children: list["Scope"] = field(default_factory=list)
    uses: list[tuple[ast.Name, tuple["Binder", ...]]] = field(default_factory=list)
    needs: set[tuple[str, "Scope | Binder"]] = field(default_factory=set)
    nonlocals: dict[str, ast.Nonlocal] = field(default_factory=dict)
    writes: list[tuple[ast.Name, tuple["Binder", ...]]] = field(default_factory=list)
    touched: dict[str, list[ast.Name]] = field(default_factory=dict)
    changes: set[tuple[str, "Scope | Binder"]] = field(default_factory=set)

    def binds(self, name: str) -> bool:
        return name in self.params or name in self.stored

    def changed_names(self) -> frozenset[str]:
        return frozenset(name for name, _ in self.changes)

    def captures(self) -> list[str]:
        return sorted(name for name, _ in self.needs)

    def unstable(self) -> set[str]:
        return {n for n in self.stored if self.stores.get(n, 0) + (n in self.params) > 1 or n in self.looped}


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
    changes: frozenset[str] = frozenset()


@dataclass
class Made:
    value: FunctionValue
    inner: Scope
    creator: Scope
    repeated: bool


@dataclass
class Called:
    inner: Scope
    creator: Scope
    site: ast.AST


@dataclass
class Nest:
    fresh: Callable[[], str]
    scopes: dict[ast.AST, Scope] = field(default_factory=dict)
    binders: dict[ast.AST, Binder] = field(default_factory=dict)
    made: list[Made] = field(default_factory=list)
    called: list[Called] = field(default_factory=list)


def owner(b: Bound) -> Scope:
    return b if isinstance(b, Scope) else b.owner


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
        self.loops = 0

    def visit(self, node: ast.AST) -> None:
        if isinstance(node, ast.FunctionDef):
            self.define(node)
        elif isinstance(node, ast.Lambda):
            self.child(node, nested(self.scope.name, f"{LAMBDA}{self.nest.fresh()}"))
        elif isinstance(node, COMPREHENSIONS):
            self.comprehension(node)
        elif isinstance(node, ast.Name):
            self.name(node)
        elif isinstance(node, ast.Nonlocal):
            for name in node.names:
                self.scope.nonlocals.setdefault(name, node)
        else:
            if isinstance(node, ast.ExceptHandler) and node.name is not None:
                self.scope.stored.add(node.name)
                self.store(node.name)
            looping = isinstance(node, ast.For | ast.While | ast.AsyncFor)
            self.loops += looping
            for child in children(node):
                self.visit(child)
            self.loops -= looping

    def store(self, name: str) -> None:
        self.scope.stores[name] = self.scope.stores.get(name, 0) + 1
        if self.loops:
            self.scope.looped.add(name)

    def name(self, node: ast.Name) -> None:
        shadowed = any(node.id in b.names for b in self.context)
        if not shadowed:
            self.scope.touched.setdefault(node.id, []).append(node)
        read = isinstance(node.ctx, ast.Load)
        if read or (not shadowed and node.id in self.scope.nonlocals):
            self.scope.uses.append((node, tuple(self.context)))
            self.scope.writes += [] if read else [self.scope.uses[-1]]
        elif not shadowed:
            self.scope.stored.add(node.id)
            self.store(node.id)

    def comprehension(self, node: Comprehension) -> None:
        self.visit(node.generators[0].iter)
        binder = self.nest.binders[node] = Binder(self.scope, comprehension_targets(node))
        self.context.append(binder)
        for k, g in enumerate(node.generators):
            for part in [*([g.iter] if k else []), *g.ifs]:
                self.visit(part)
        for part in comprehension_items(node):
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
    scope.params = {arg.arg for arg in every_arg(scope.node)}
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


def check_nonlocals(scope: Scope) -> None:
    for name, node in scope.nonlocals.items():
        found = None if scope.parent is None else lookup(scope.parent, name, scope.context)
        if name in scope.params:
            problem = f"`{name}` is a parameter of `{shown_name(scope.name)}` and also `nonlocal`"
        elif found is None or found.function or isinstance(found.target, Binder):
            problem = f"`nonlocal {name}` needs a variable `{name}` of a function around `{shown_name(scope.name)}`"
        else:
            continue
        raise error_at(node, Code.UNBOUND_VARIABLE, problem, help_only(f"assign `{name}` in the function around it"))


def scopes_of(root: Scope) -> list[Scope]:
    return [root, *(s for child in root.children for s in scopes_of(child))]


Free = set[tuple[str, Bound]]


def bound_uses(scope: Scope, uses: list[tuple[ast.Name, tuple[Binder, ...]]]) -> tuple[Free, list[Scope]]:
    found = [(node.id, lookup(scope, node.id, context)) for node, context in uses]
    variables = {(name, f.target) for name, f in found if f is not None and not f.function}
    return variables, [f.target for _, f in found if f is not None and f.function and isinstance(f.target, Scope)]


def outer_only(scope: Scope, found: Free) -> Free:
    return {(name, target) for name, target in found if owner(target) is not scope}


def solve_scope(scope: Scope) -> bool:
    variables, called = bound_uses(scope, scope.uses)
    written, _ = bound_uses(scope, scope.writes)
    within = [*called, *scope.children]
    needs = outer_only(scope, variables.union(*(s.needs for s in within)))
    changes = outer_only(scope, written.union(*(s.changes for s in within)))
    grown = not (needs <= scope.needs and changes <= scope.changes)
    scope.needs |= needs
    scope.changes |= changes
    return grown


def solve(root: Scope) -> None:
    inner = scopes_of(root)[1:]
    for scope in [root, *inner]:
        check_nonlocals(scope)
    while any([solve_scope(scope) for scope in inner]):
        pass


class Rewriter(ComprehensionScopes):
    def __init__(self, scope: Scope, nest: Nest, functions: Container[str]) -> None:
        self.scope = scope
        self.nest = nest
        self.functions = functions
        self.context: list[Binder] = []
        self.loops = 0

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

    def unstable(self, inner: Scope) -> frozenset[str]:
        return frozenset(
            n for n, b in inner.needs if isinstance(b, Binder) or n in b.unstable() or changed_by_child(n, b)
        )

    def made(self, inner: Scope, node: ast.AST, text: str) -> FunctionValue:
        value = FunctionValue(inner.name, self.captured(inner, node), node, text, self.unstable(inner))
        value.changed = inner.changed_names()
        return value

    def value(self, inner: Scope, node: ast.AST, text: str) -> FunctionValue:
        value = self.made(inner, node, text)
        self.nest.made.append(Made(value, inner, self.scope, bool(self.loops or self.context)))
        return value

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
            return self.value(inner, node, node.id)
        if lookup(self.scope, node.id, tuple(self.context)) is None and node.id in self.functions:
            return FunctionValue(node.id, [], node, node.id)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        inner = self.function(node.func) if isinstance(node.func, ast.Name) else None
        captures: list[ast.expr] = []
        if inner is not None:
            captures = self.captured(inner, node.func)
            self.nest.called.append(Called(inner, self.scope, node.func))
            node.func = loaded(inner.name, node.func)
        elif not isinstance(node.func, ast.Name):
            node.func = self.visit(node.func)
        node.args = [*captures, *(self.visit(a) for a in node.args)]
        node.keywords = [self.visit(k) for k in node.keywords]
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.expr:
        return self.value(self.nest.scopes[node], node, source_text(node))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return NestedDef(self.made(self.nest.scopes[node], node, node.name))

    def visit_Nonlocal(self, node: ast.Nonlocal) -> ast.stmt:
        return placed(ast.Pass(), node)

    def repeating(self, node: ast.stmt) -> ast.stmt:
        self.loops += 1
        self.generic_visit(node)
        self.loops -= 1
        return node

    visit_For = repeating
    visit_AsyncFor = repeating
    visit_While = repeating

    def enter(self, node: Comprehension) -> None:
        self.context.append(self.nest.binders[node])

    def leave(self) -> None:
        self.context.pop()


def changed_by_child(name: str, scope: Scope) -> bool:
    return any((name, scope) in child.changes for child in scope.children)


def before(a: ast.AST, b: ast.AST) -> bool:
    return (*order_of(a), getattr(a, "col_offset", 0)) < (*order_of(b), getattr(b, "col_offset", 0))


def alone(made: Made, nest: Nest, name: str, bound: Bound) -> bool:
    if not isinstance(bound, Scope):
        return False
    inner, site = made.inner, made.value
    others = any(name in {n for n, _ in c.needs} for c in bound.children if c is not inner)
    calls = [c for c in nest.called if c.inner is inner]
    return (
        made.creator is bound
        and inner.parent is bound
        and not made.repeated
        and not others
        and sum(m.inner is inner for m in nest.made) == 1
        and all(before(a, site) for a in bound.touched.get(name, []))
        and all(c.creator is bound and before(c.site, site) for c in calls)
    )


def settle_sharing(nest: Nest) -> None:
    for made in nest.made:
        made.value.shared = frozenset(n for n, b in made.inner.needs if not alone(made, nest, n, b))


def template() -> ast.FunctionDef:
    node = ast.parse("def f():\n    pass").body[0]
    assert isinstance(node, ast.FunctionDef)
    return node


def lifted_node(scope: Scope, body: list[ast.stmt]) -> ast.FunctionDef:
    source = scope.node
    node = source if isinstance(source, ast.FunctionDef) else template()
    params = [placed(ast.arg(name), source) for name in scope.captures()]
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
        placed(node, source)
    return node


def rewritten(scope: Scope, nest: Nest, functions: Container[str]) -> list[ast.stmt]:
    rewriter = Rewriter(scope, nest, functions)
    if isinstance(scope.node, ast.Lambda):
        value = rewriter.visit(scope.node.body)
        return [placed(ast.Return(value), scope.node.body)]
    return [rewriter.visit(s) for s in scope.node.body]


def lift_closures(
    func: ast.FunctionDef, name: str, fresh: Callable[[], str], functions: Container[str], lifted: dict[str, Lifted]
) -> None:
    nest = Nest(fresh)
    root = Scope(func, name, None)
    collect(root, nest)
    if not root.children and not root.nonlocals and not any(n.id in functions for n, _ in root.uses):
        return
    solve(root)
    bodies = {s.name: rewritten(s, nest, functions) for s in scopes_of(root)}
    func.body = bodies.pop(name)
    settle_sharing(nest)
    for scope in scopes_of(root)[1:]:
        node = lifted_node(scope, bodies[scope.name])
        lifted[scope.name] = Lifted(node, len(scope.needs), isinstance(scope.node, ast.Lambda), scope.changed_names())
