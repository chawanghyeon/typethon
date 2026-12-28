import ast
from collections.abc import Callable, Container
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.function_names import FIELD_LOCAL, LAMBDA, nested, shown_name
from typethon.middle.program import FunctionValue, NestedDef
from typethon.syntax.astutil import order_of, placed, source_text
from typethon.syntax.names import read_as
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import (
    Bound,
    Comprehension,
    ComprehensionScopes,
    Scope,
    around,
    function_of,
    holder,
    inner_functions,
    names_module,
    scope_table,
    within,
)
from typethon.syntax.walk import nodes_in, own_nodes

VARIABLE = (Bound.PARAMETER, Bound.STORED, Bound.LEAKED, Bound.DELETED, Bound.CAUGHT)
LOOPS = (ast.For, ast.While, ast.AsyncFor)
Needed = tuple[str, Scope]


@dataclass(eq=False)
class Closure:
    node: ast.FunctionDef | ast.Lambda
    scope: Scope
    name: str
    parent: "Closure | None" = None
    children: list["Closure"] = field(default_factory=list)
    calls: set["Closure"] = field(default_factory=set)
    needs: set[Needed] = field(default_factory=set)
    changes: set[Needed] = field(default_factory=set)
    unstable: frozenset[str] = frozenset()

    def changed_names(self) -> frozenset[str]:
        return frozenset(name for name, _ in self.changes)

    def captures(self) -> list[str]:
        return sorted(name for name, _ in self.needs)


@dataclass
class Lifted:
    node: ast.FunctionDef
    captures: int
    lam: bool
    changes: frozenset[str] = frozenset()


@dataclass
class Made:
    value: FunctionValue
    inner: Closure
    creator: Closure
    repeated: bool


@dataclass
class Called:
    inner: Closure
    creator: Closure
    site: ast.AST


@dataclass
class Nest:
    fresh: Callable[[], str]
    functions: Container[str]
    closures: dict[ast.AST, Closure] = field(default_factory=dict)
    scopes: dict[ast.AST, Scope] = field(default_factory=dict)
    made: list[Made] = field(default_factory=list)
    called: list[Called] = field(default_factory=list)

    def meant(self, found: Scope | None, name: str) -> Scope | Closure | None:
        site = None if found is None else found.sites[name][0]
        return None if site is None or isinstance(site, ast.ClassDef) else self.closures.get(site, found)

    def target(self, scope: Scope, name: str) -> Scope | Closure | None:
        return self.meant(holder(scope, name), name)

    def owner(self, scope: Scope) -> Closure:
        return self.closures[function_of(scope).node]


def child_name(node: ast.FunctionDef | ast.Lambda, closure: Closure, defined: list[ast.FunctionDef], nest: Nest) -> str:
    if isinstance(node, ast.Lambda):
        return f"{LAMBDA}{nest.fresh()}"
    if any(other.name == node.name for other in defined):
        raise error_at(
            node,
            Code.NAME_CONFLICT,
            f"`{shown_name(node.name)}` is defined twice in `{shown_name(closure.name)}`",
            help_only("give each nested function its own name"),
        )
    defined.append(node)
    return node.name


def collect(closure: Closure, nest: Nest) -> None:
    nest.closures[closure.node] = closure
    nest.scopes.update((part.node, part) for part in within(closure.scope))
    defined: list[ast.FunctionDef] = []
    for scope in inner_functions(closure.scope):
        node = scope.node
        assert isinstance(node, ast.FunctionDef | ast.Lambda)
        name = child_name(node, closure, defined, nest)
        child = Closure(node, scope, nested(closure.name, name), closure)
        closure.children.append(child)
        collect(child, nest)
    variables = closure.scope.names(*VARIABLE)
    for node in defined:
        if node.name in variables:
            raise error_at(
                node,
                Code.NAME_CONFLICT,
                f"`{shown_name(node.name)}` names both a nested function and a variable of "
                f"`{shown_name(closure.name)}`",
                help_only("rename one"),
            )


def check_nonlocals(closure: Closure, nest: Nest) -> None:
    for name, node in closure.scope.outer.items():
        found = nest.meant(around(closure.scope, name), name)
        if name in closure.scope.names(Bound.PARAMETER):
            problem = f"`{name}` is a parameter of `{shown_name(closure.name)}` and also `nonlocal`"
        elif not isinstance(found, Scope) or isinstance(found.node, Comprehension):
            problem = f"`nonlocal {name}` needs a variable `{name}` of a function around `{shown_name(closure.name)}`"
        else:
            continue
        raise error_at(node, Code.UNBOUND_VARIABLE, problem, help_only(f"assign `{name}` in the function around it"))


def closures_of(root: Closure) -> list[Closure]:
    return [root, *(c for child in root.children for c in closures_of(child))]


def unstable_names(closure: Closure) -> frozenset[str]:
    sites = closure.scope.sites
    repeated = {id(n) for n in nodes_in(n for n in own_nodes(closure.node) if isinstance(n, LOOPS))}
    names = closure.scope.names(*VARIABLE)
    return frozenset(n for n in names if len(sites[n]) > 1 or id(sites[n][0]) in repeated)


def outer_only(closure: Closure, found: set[Needed]) -> set[Needed]:
    return {(name, scope) for name, scope in found if function_of(scope) is not closure.scope}


def settle_uses(closure: Closure, nest: Nest) -> None:
    for part in within(closure.scope):
        for node in [*part.reads, *part.rebinds]:
            found = nest.target(part, node.id)
            if isinstance(found, Closure):
                closure.calls.add(found)
            elif found is not None:
                closure.needs |= outer_only(closure, {(node.id, found)})
    written = {(n.id, nest.target(closure.scope, n.id)) for n in closure.scope.rebinds}
    closure.changes |= outer_only(closure, {(name, found) for name, found in written if isinstance(found, Scope)})


def grow(closure: Closure) -> bool:
    inner = [*closure.calls, *closure.children]
    needs = outer_only(closure, set[Needed]().union(*(c.needs for c in inner)))
    changes = outer_only(closure, set[Needed]().union(*(c.changes for c in inner)))
    grown = not (needs <= closure.needs and changes <= closure.changes)
    closure.needs |= needs
    closure.changes |= changes
    return grown


def solve(root: Closure, nest: Nest) -> None:
    every = closures_of(root)
    for closure in every:
        check_nonlocals(closure, nest)
    for closure in every:
        closure.unstable = unstable_names(closure)
        settle_uses(closure, nest)
    while any([grow(closure) for closure in every[1:]]):
        pass


class Rewriter(ComprehensionScopes):
    def __init__(self, closure: Closure, nest: Nest) -> None:
        self.closure = closure
        self.nest = nest
        self.scopes = [closure.scope]
        self.loops = 0

    def captured(self, inner: Closure, site: ast.AST) -> list[ast.expr]:
        for name, scope in inner.needs:
            if holder(self.scopes[-1], name) is not scope:
                raise error_at(
                    site,
                    Code.NAME_CONFLICT,
                    f"`{shown_name(inner.name)}` uses the `{name}` of `{shown_name(self.nest.owner(scope).name)}`, "
                    f"but `{name}` here is another variable",
                    help_only(f"rename one of the variables named `{name}`"),
                )
        return [loaded(name, site) for name in inner.captures()]

    def is_unstable(self, name: str, scope: Scope) -> bool:
        owner = self.nest.owner(scope)
        changed = any((name, scope) in child.changes for child in owner.children)
        return changed or scope is not owner.scope or name in owner.unstable

    def made(self, inner: Closure, node: ast.AST, text: str) -> FunctionValue:
        unstable = frozenset(name for name, scope in inner.needs if self.is_unstable(name, scope))
        value = FunctionValue(inner.name, self.captured(inner, node), node, text, unstable)
        value.changed = inner.changed_names()
        return value

    def value(self, inner: Closure, node: ast.AST, text: str) -> FunctionValue:
        value = self.made(inner, node, text)
        self.nest.made.append(Made(value, inner, self.closure, self.loops > 0 or len(self.scopes) > 1))
        return value

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if not isinstance(node.ctx, ast.Load) or names_module(node):
            return node
        found = self.nest.target(self.scopes[-1], node.id)
        if isinstance(found, Closure):
            return self.value(found, node, shown_name(node.id))
        if found is None and node.id in self.nest.functions:
            return FunctionValue(node.id, [], node, node.id)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        name = func.id if isinstance(func, ast.Name) and not names_module(func) else None
        inner = None if name is None else self.nest.target(self.scopes[-1], name)
        captures: list[ast.expr] = []
        if isinstance(inner, Closure):
            captures = self.captured(inner, func)
            self.nest.called.append(Called(inner, self.closure, func))
            node.func = loaded(inner.name, func)
        elif not isinstance(func, ast.Name):
            node.func = self.visit(func)
        node.args = [*captures, *(self.visit(a) for a in node.args)]
        node.keywords = [self.visit(k) for k in node.keywords]
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.expr:
        return self.value(self.nest.closures[node], node, source_text(node))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return NestedDef(self.made(self.nest.closures[node], node, shown_name(node.name)))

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
        self.scopes.append(self.nest.scopes[node])

    def leave(self) -> None:
        self.scopes.pop()


def before(a: ast.AST, b: ast.AST) -> bool:
    return (*order_of(a), getattr(a, "col_offset", 0)) < (*order_of(b), getattr(b, "col_offset", 0))


def touches(scope: Scope, name: str) -> list[ast.Name]:
    reads = [n for part in within(scope) if holder(part, name) is scope for n in read_as(part.reads, name)]
    return [*reads, *read_as([*scope.sites[name], *scope.rebinds], name)]


def alone(made: Made, nest: Nest, name: str, scope: Scope) -> bool:
    bound = nest.owner(scope)
    if scope is not bound.scope or name.startswith(FIELD_LOCAL):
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
        and all(before(a, site) for a in touches(scope, name))
        and all(c.creator is bound and before(c.site, site) for c in calls)
    )


def settle_sharing(nest: Nest) -> None:
    for made in nest.made:
        made.value.shared = frozenset(n for n, b in made.inner.needs if not alone(made, nest, n, b))


def template() -> ast.FunctionDef:
    node = ast.parse("def f():\n    pass").body[0]
    assert isinstance(node, ast.FunctionDef)
    return node


def lifted_node(closure: Closure, body: list[ast.stmt]) -> ast.FunctionDef:
    source = closure.node
    node = source if isinstance(source, ast.FunctionDef) else template()
    params = [placed(ast.arg(name), source) for name in closure.captures()]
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
    node.name, node.body = closure.name, body
    if isinstance(source, ast.Lambda):
        node.returns, node.decorator_list = None, []
        placed(node, source)
    return node


def rewritten(closure: Closure, nest: Nest) -> list[ast.stmt]:
    rewriter = Rewriter(closure, nest)
    if isinstance(closure.node, ast.Lambda):
        value = rewriter.visit(closure.node.body)
        return [placed(ast.Return(value), closure.node.body)]
    return [rewriter.visit(s) for s in closure.node.body]


def uses_function(scope: Scope, functions: Container[str]) -> bool:
    return any(n.id in functions for part in within(scope) for n in part.reads)


def lift_closures(
    func: ast.FunctionDef, name: str, fresh: Callable[[], str], functions: Container[str], lifted: dict[str, Lifted]
) -> None:
    nest = Nest(fresh, functions)
    root = Closure(func, scope_table(func), name)
    collect(root, nest)
    if not root.children and not root.scope.outer and not uses_function(root.scope, functions):
        return
    solve(root, nest)
    bodies = {c.name: rewritten(c, nest) for c in closures_of(root)}
    func.body = bodies.pop(name)
    settle_sharing(nest)
    for closure in closures_of(root)[1:]:
        node = lifted_node(closure, bodies[closure.name])
        lam = isinstance(closure.node, ast.Lambda)
        lifted[closure.name] = Lifted(node, len(closure.needs), lam, closure.changed_names())
