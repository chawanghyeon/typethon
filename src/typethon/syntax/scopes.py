import ast
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Container, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum

from typethon.syntax.walk import Transformer, Visitor, copied, own_nodes, walk

Function = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda
Comprehension = ast.ListComp | ast.GeneratorExp | ast.SetComp | ast.DictComp
Block = Function | ast.ClassDef | ast.Module | Comprehension
SLOT = "slot"


def names_module(node: ast.AST) -> bool:
    return SLOT in vars(node)


class Bound(Enum):
    PARAMETER = "parameter"
    STORED = "stored"
    LEAKED = "leaked"
    DELETED = "deleted"
    CAUGHT = "caught"
    CAPTURED = "captured"
    DEFINED = "defined"
    TARGET = "target"


CONTEXTS: dict[type[ast.AST], Bound] = {ast.Store: Bound.STORED, ast.Del: Bound.DELETED}
NAMING: dict[type[ast.AST], tuple[Bound, str]] = {
    ast.arg: (Bound.PARAMETER, "arg"),
    ast.FunctionDef: (Bound.DEFINED, "name"),
    ast.AsyncFunctionDef: (Bound.DEFINED, "name"),
    ast.ClassDef: (Bound.DEFINED, "name"),
    ast.ExceptHandler: (Bound.CAUGHT, "name"),
    ast.MatchAs: (Bound.CAPTURED, "name"),
    ast.MatchStar: (Bound.CAPTURED, "name"),
    ast.MatchMapping: (Bound.CAPTURED, "rest"),
}


def binding(node: ast.AST) -> tuple[Bound, str] | None:
    if isinstance(node, ast.Name):
        kind = CONTEXTS.get(type(node.ctx))
        return None if kind is None else (kind, node.id)
    found = NAMING.get(type(node))
    name: str | None = None if found is None else getattr(node, found[1])
    return None if found is None or name is None else (found[0], name)


def binder_name(node: ast.AST) -> str | None:
    found = None if isinstance(node, ast.Name | ast.arg) else binding(node)
    return None if found is None else found[1]


def bound_within(tree: ast.AST) -> dict[Bound, set[str]]:
    found: dict[Bound, set[str]] = defaultdict(set)
    for node in walk(tree):
        bound = binding(node)
        if bound is not None:
            found[bound[0]].add(bound[1])
    return found


def bound_in(node: ast.AST) -> tuple[set[str], set[str]]:
    found = bound_within(node)
    return found[Bound.STORED], found[Bound.PARAMETER]


def bound_names(node: ast.AST) -> set[str]:
    found = bound_within(node)
    return found[Bound.STORED] | found[Bound.PARAMETER] | found[Bound.CAUGHT]


def names_held_in(node: Function) -> set[str]:
    return {name for part in [node.args, *inner_parts(node)] for names in bound_within(part).values() for name in names}


def names_inside(tree: ast.AST) -> set[str]:
    return {name for n in walk(tree) if isinstance(n, Function) for name in names_held_in(n)}


def parameter_names(args: ast.AST) -> set[str]:
    return bound_in(args)[1]


def global_names(nodes: Iterable[ast.AST], kind: type[ast.Global | ast.Nonlocal] = ast.Global) -> set[str]:
    return {name for n in nodes if isinstance(n, kind) for name in n.names}


def comprehension_items(e: Comprehension) -> list[ast.expr]:
    return [e.key, e.value] if isinstance(e, ast.DictComp) else [e.elt]


def target_names(e: Comprehension) -> list[ast.Name]:
    return [n for g in e.generators for n in walk(g.target) if isinstance(n, ast.Name)]


def comprehension_targets(e: Comprehension) -> set[str]:
    return {n.id for n in target_names(e)}


@dataclass(eq=False)
class Scope:
    node: Block
    parent: "Scope | None" = None
    children: list["Scope"] = field(default_factory=list)
    kinds: dict[Bound, set[str]] = field(default_factory=lambda: defaultdict(set))
    sites: dict[str, list[ast.AST]] = field(default_factory=dict)
    reads: list[ast.Name] = field(default_factory=list)
    rebinds: list[ast.Name] = field(default_factory=list)
    outer: dict[str, ast.Global | ast.Nonlocal] = field(default_factory=dict)

    def bind(self, kind: Bound, name: str, node: ast.AST) -> None:
        self.kinds[kind].add(name)
        self.sites.setdefault(name, []).append(node)

    def names(self, *kinds: Bound) -> set[str]:
        return set[str]().union(*(self.kinds[kind] for kind in kinds))


def inner_parts(node: Block) -> list[ast.AST]:
    if isinstance(node, ast.Lambda):
        return [node.body]
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Module):
        return list(node.body)
    first, *rest = node.generators
    return [*first.ifs, *(part for g in rest for part in [g.iter, *g.ifs]), *comprehension_items(node)]


class ScopeBuilder(Visitor):
    def __init__(self, scope: Scope) -> None:
        self.scope = scope

    def fill(self) -> None:
        node = self.scope.node
        if isinstance(node, Function):
            for arg in own_parameters(node.args):
                self.scope.bind(Bound.PARAMETER, arg.arg, arg)
        elif isinstance(node, Comprehension):
            for name in target_names(node):
                self.scope.bind(Bound.TARGET, name.id, name)
        for part in inner_parts(node):
            self.visit(part)

    def opened(self, node: Block) -> None:
        around = self.scope
        self.scope = Scope(node, around)
        around.children.append(self.scope)
        self.fill()
        self.scope = around

    def generic_visit(self, node: ast.AST) -> None:
        found = binding(node)
        if found is not None:
            self.scope.bind(*found, node)
        super().generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.scope.bind(Bound.DEFINED, node.name, node)
        self.opened(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.scope.bind(Bound.DEFINED, node.name, node)
        for part in [*node.decorator_list, *node.bases, *node.keywords]:
            self.visit(part)
        self.opened(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self.opened(node)

    def comprehension(self, node: Comprehension) -> None:
        self.visit(node.generators[0].iter)
        self.opened(node)

    visit_ListComp = comprehension
    visit_SetComp = comprehension
    visit_GeneratorExp = comprehension
    visit_DictComp = comprehension

    def visit_Global(self, node: ast.Global | ast.Nonlocal) -> None:
        for name in node.names:
            self.scope.outer.setdefault(name, node)

    visit_Nonlocal = visit_Global

    def visit_Name(self, node: ast.Name) -> None:
        if names_module(node):
            return
        kind = CONTEXTS.get(type(node.ctx))
        if kind is None:
            self.scope.reads.append(node)
            return
        scope = self.scope
        while isinstance(scope.node, Comprehension) and node.id not in scope.sites and scope.parent is not None:
            scope = scope.parent
        if node.id in scope.outer:
            scope.rebinds.append(node)
        elif not isinstance(scope.node, Comprehension):
            scope.bind(kind if scope is self.scope else Bound.LEAKED, node.id, node)


def scope_table(node: Function | ast.ClassDef | ast.Module) -> Scope:
    root = Scope(node)
    ScopeBuilder(root).fill()
    return root


def around(scope: Scope, name: str) -> Scope | None:
    outer = scope.parent
    while outer is not None and (isinstance(outer.node, ast.ClassDef) or name not in outer.sites):
        outer = outer.parent
    return outer


def holder(scope: Scope, name: str) -> Scope | None:
    return scope if name in scope.sites else around(scope, name)


def names_elsewhere(tree: ast.Module, stores: Sequence[ast.Name | ast.arg]) -> set[ast.Name]:
    names = {n.id if isinstance(n, ast.Name) else n.arg for n in stores}
    found: set[ast.Name] = set()
    work = [scope_table(tree)] if stores else []
    while work:
        scope = work.pop()
        work += scope.children
        bound = [n for name in names & scope.sites.keys() for n in scope.sites[name] if isinstance(n, ast.Name)]
        for n in [*(r for r in scope.reads if r.id in names), *bound]:
            held = holder(scope, n.id)
            if held is not None and not any(site in stores for site in held.sites[n.id]):
                found.add(n)
    return found


def function_of(scope: Scope) -> Scope:
    while not isinstance(scope.node, Function) and scope.parent is not None:
        scope = scope.parent
    return scope


def within(scope: Scope) -> list[Scope]:
    return [scope, *(s for c in scope.children if not isinstance(c.node, Function) for s in within(c))]


def scopes_in(scope: Scope) -> list[Scope]:
    return [scope, *(s for child in scope.children for s in scopes_in(child))]


def names_from_outside(node: Function) -> set[str]:
    scopes = scopes_in(scope_table(node))
    return {n.id for s in scopes for n in [*s.reads, *s.rebinds] if holder(s, n.id) is None}


def names_rebound(tree: ast.Module) -> set[str]:
    return {n.id for scope in scopes_in(scope_table(tree)) for n in scope.rebinds}


def assignments_of(nodes: Iterable[ast.AST], name: str) -> list[ast.AST]:
    root = Scope(ast.Module([], []))
    for node in nodes:
        ScopeBuilder(root).visit(node)
    bound = [n for n in root.sites.get(name, []) if isinstance(n, ast.Name | ast.pattern)]
    inner = [part for part in scopes_in(root) if isinstance(part.outer.get(name), ast.Nonlocal)]
    return [*bound, *(n for part in inner if around(part, name) is None for n in part.rebinds if n.id == name)]


def inner_functions(scope: Scope) -> list[Scope]:
    return [f for c in scope.children for f in ([c] if isinstance(c.node, Function) else inner_functions(c))]


def visit_item(node: Comprehension, visitor: Transformer) -> None:
    if isinstance(node, ast.DictComp):
        node.key, node.value = visitor.visit(node.key), visitor.visit(node.value)
    else:
        node.elt = visitor.visit(node.elt)


class ComprehensionScopes(Transformer, ABC):
    @abstractmethod
    def enter(self, node: Comprehension) -> None: ...

    @abstractmethod
    def leave(self) -> None: ...

    def comprehension(self, node: Comprehension) -> ast.expr:
        first = node.generators[0]
        first.iter = self.visit(first.iter)
        self.enter(node)
        for k, g in enumerate(node.generators):
            g.iter = self.visit(g.iter) if k else g.iter
            g.ifs = [self.visit(i) for i in g.ifs]
        visit_item(node, self)
        self.leave()
        return node

    visit_ListComp = comprehension
    visit_SetComp = comprehension
    visit_GeneratorExp = comprehension
    visit_DictComp = comprehension


class Shadowing(Transformer):
    def __init__(self) -> None:
        self.hidden: list[set[str]] = []

    def hides(self, path: str) -> bool:
        return any(path.partition(".")[0] in found for found in self.hidden)

    def scope(self, node: Function) -> ast.AST:
        self.hidden.append(names_held_in(node))
        try:
            self.generic_visit(node)
        finally:
            self.hidden.pop()
        return node

    visit_FunctionDef = scope
    visit_AsyncFunctionDef = scope
    visit_Lambda = scope

    def visible(self, e: ast.expr, names: Container[str]) -> str | None:
        if not isinstance(e, ast.Name) or e.id not in names or names_module(e):
            return None
        return None if self.hides(e.id) else e.id


class Redefined(Shadowing):
    def __init__(self, names: Mapping[str, str]) -> None:
        super().__init__()
        self.names = names

    def visit_Name(self, node: ast.Name) -> ast.Name:
        found = self.visible(node, self.names)
        node.id = node.id if found is None else self.names[found]
        return node

    def visit_FunctionDef(self, node: Function) -> ast.AST:
        if not isinstance(node, ast.Lambda) and not self.hidden:
            node.name = self.names.get(node.name, node.name)
        return self.scope(node)

    visit_AsyncFunctionDef = visit_FunctionDef


def kept_iterators(nodes: list[ast.AST]) -> set[str]:
    functions = [n for n in nodes if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    makers = {f.name for f in functions if any(isinstance(n, ast.Yield | ast.YieldFrom) for n in own_nodes(f))}
    calls = [(n.targets, n.value.func) for n in nodes if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)]
    made = [targets for targets, func in calls if isinstance(func, ast.Name) and func.id in makers]
    return {target.id for targets in made for target in targets if isinstance(target, ast.Name)}


def second_copy(body: list[ast.stmt], mark: str) -> list[ast.stmt]:
    whole = ast.Module(copied(body), [])
    own = own_nodes(whole)
    defined = [n.name for n in own if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    names = {name: f"{mark}_{name}" for name in kept_iterators(own)} | {name: f"{name}{mark}" for name in defined}
    renamer = Redefined(names)
    return [renamer.visit(s) for s in whole.body]


class NameMap(Transformer):
    def __init__(self, names: Mapping[str, str]) -> None:
        self.names = names

    def visit_Name(self, node: ast.Name) -> ast.Name:
        node.id = node.id if names_module(node) else self.names.get(node.id, node.id)
        return node


class ScopeMap(NameMap):
    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.arg = self.names.get(node.arg, node.arg)
        self.generic_visit(node)
        return node

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        self.generic_visit(node)
        node.name = self.names.get(node.name or "", node.name)
        return node


def calls_of_inner(body: list[ast.stmt]) -> list[tuple[ast.Call, ast.arguments]]:
    calls = {n.func: n for s in body for n in walk(s) if isinstance(n, ast.Call)}
    found: list[tuple[ast.Call, ast.arguments]] = []
    for scope in scopes_in(scope_table(ast.Module(body, []))):
        for func in [n for n in scope.reads if n in calls]:
            held = holder(scope, func.id)
            site = None if held is None else held.sites[func.id][0]
            if isinstance(site, ast.FunctionDef | ast.AsyncFunctionDef):
                found.append((calls[func], site.args))
    return found


def rename_keywords(body: list[ast.stmt], names: Mapping[str, str]) -> None:
    for call, args in calls_of_inner(body):
        params = {a.arg for a in [*args.args, *args.kwonlyargs]}
        for keyword in call.keywords:
            if keyword.arg in params:
                keyword.arg = names.get(keyword.arg or "", keyword.arg)


def hide_locals(tree: ast.AST) -> None:
    for node in walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        names, given = bound_in(node)
        for n in walk(node):
            if isinstance(n, ast.Name) and n.id in names - given and not n.id.startswith("$"):
                n.id = f"$_{n.id}"


def parameters_named(node: ast.AST, name: str) -> list[ast.arg]:
    return [n for n in walk(node) if isinstance(n, ast.arg) and n.arg == name]


def own_parameters(a: ast.arguments) -> list[ast.arg]:
    packed = [arg for arg in (a.vararg, a.kwarg) if arg is not None]
    return [*a.posonlyargs, *a.args, *packed, *a.kwonlyargs]
