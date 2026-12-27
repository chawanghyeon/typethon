import ast
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at
from typethon.middle.function_names import INIT
from typethon.middle.program import Bindings
from typethon.syntax.astutil import order_of, placed
from typethon.syntax.names import is_store, loaded_names, names_within, read_names
from typethon.syntax.scopes import SLOT, Comprehension, bound_in, bound_names, own_parameters
from typethon.syntax.statements import assigned_targets, assigned_value
from typethon.syntax.walk import Transformer, children, copied, parents_in, walk
from typethon.validate.class_shape import Constant, constant
from typethon.validate.function_rules import declared_global
from typethon.validate.syntax import collected


def stored_names(target: ast.expr) -> list[ast.Name]:
    if isinstance(target, ast.Tuple):
        return [n for part in target.elts for n in stored_names(part)]
    return [target] if isinstance(target, ast.Name) else []


class Resolver:
    def __init__(
        self,
        fresh: Callable[[], str],
        bindings: Bindings,
        split: dict[ast.For, set[str]],
        branches: dict[int, set[str]] | None = None,
    ) -> None:
        self.fresh = fresh
        self.bindings = bindings
        self.split = split
        self.branches = branches or {}
        self.ribs: list[dict[str, str]] = []
        self.bound: set[str] = set()
        self.caught: set[str] = set()
        self.reads: list[ast.Name] = []
        self.globals: frozenset[str] = frozenset()
        self.unread: set[str] = set()
        self.dropped: set[ast.Name] = set()

    def visit(self, node: ast.AST) -> None:
        getattr(self, f"scope_{type(node).__name__}", self.generic)(node)

    def visit_all(self, nodes: Iterable[ast.AST]) -> None:
        for node in nodes:
            self.visit(node)

    def generic(self, node: ast.AST) -> None:
        self.visit_all(children(node))

    def innermost(self, name: str) -> str | None:
        return next((rib[name] for rib in reversed(self.ribs) if name in rib), None)

    def scope_Tuple(self, e: ast.Tuple) -> None:
        if isinstance(e.ctx, ast.Store):
            stored = stored_names(e)
            last, read = {n.id: n for n in stored}, loaded_names(e)
            again = {n for n in stored if last[n.id] is not n and n.id not in read}
            self.dropped |= again | {n for n in stored if n.id in self.unread}
        self.generic(e)

    def scope_Name(self, n: ast.Name) -> None:
        key = n.id + self.fresh() if n in self.dropped else vars(n).get(SLOT) or self.innermost(n.id)
        if key is not None:
            self.bindings.keys[n] = key
        elif is_store(n) and n.id not in self.globals:
            self.bound.add(n.id)
        else:
            self.reads.append(n)

    def bind(self, target: ast.expr, rib: dict[str, str]) -> None:
        for n in walk(target):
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
        self.visit(collected(e))
        self.ribs.pop()

    scope_GeneratorExp = scope_ListComp
    scope_SetComp = scope_ListComp
    scope_DictComp = scope_ListComp

    def scope_Lambda(self, e: ast.Lambda) -> None:
        self.visit(e.args)
        self.ribs.append({a.arg: a.arg + self.fresh() for a in walk(e.args) if isinstance(a, ast.arg)})
        self.visit(e.body)
        self.ribs.pop()

    def scope_For(self, s: ast.For) -> None:
        self.visit(s.iter)
        rib = {name: name + self.fresh() for name in sorted(self.split.get(s, ()))}
        self.ribs.append(rib)
        self.visit_all([s.target, *s.body])
        self.ribs.pop()
        self.visit_all(s.orelse)

    def scope_If(self, s: ast.If) -> None:
        self.visit(s.test)
        for block in (s.body, s.orelse):
            self.ribs.append({name: name + self.fresh() for name in sorted(self.branches.get(id(block), ()))})
            self.visit_all(block)
            self.ribs.pop()

    def scope_ExceptHandler(self, h: ast.ExceptHandler) -> None:
        self.visit_all([] if h.type is None else [h.type])
        rib = {}
        if h.name is not None:
            self.bindings.hidden[h] = self.innermost(h.name) or h.name
            rib[h.name] = self.bindings.handlers[h] = h.name + self.fresh()
            self.caught.add(h.name)
        self.ribs.append(rib)
        self.visit_all(h.body)
        self.ribs.pop()


Parents = dict[ast.AST, ast.AST]


def blocks_of(node: ast.AST) -> list[list[ast.stmt]]:
    found = [getattr(node, name, None) for name in ("body", "orelse", "finalbody")]
    return [block for block in found if isinstance(block, list)]


def assigns_name(s: ast.stmt, name: str) -> bool:
    return isinstance(s, ast.Assign | ast.AnnAssign) and s.value is not None and name in bound_names(s)


def assigned_before(n: ast.Name, loop: ast.For, parents: Parents, bindings: Bindings) -> bool:
    child: ast.AST = n
    while (parent := parents.get(child)) is not None:
        for block in blocks_of(parent):
            at = next((i for i, s in enumerate(block) if s is child), None)
            if at is None:
                continue
            here = next((i for i, s in enumerate(block) if any(loop is inner for inner in walk(s))), None)
            if here == at:
                return False
            start = here + 1 if here is not None and here < at else 0
            if any(assigns_name(s, n.id) for s in block[start:at]):
                return True
            if here is not None:
                return False
        if isinstance(parent, ast.For) and child in parent.body and n.id in read_names(parent.target):
            return True
        child = parent
    return False


def separable(loop: ast.For, name: str, every: list[ast.Name], parents: Parents, bindings: Bindings) -> bool:
    inside = {id(n) for n in bindings.names_in([loop.target, *loop.body], {name})}
    outside = [n for n in every if id(n) not in inside]
    reads = [n for n in outside if not is_store(n) or isinstance(parents[n], ast.AugAssign)]
    return bool(outside) and all(assigned_before(n, loop, parents, bindings) for n in reads)


def parameters(func: ast.FunctionDef) -> set[str]:
    return {a.arg for a in own_parameters(func.args)}


def never_read(func: ast.FunctionDef, shared: frozenset[str]) -> set[str]:
    if func.name == INIT:
        return set()
    names = names_within(func)
    changed = {id(n.target) for n in walk(func) if isinstance(n, ast.AugAssign)}
    read = {n.id for n in names if not is_store(n) or id(n) in changed}
    return {n.id for n in names} - read - shared - parameters(func)


def resolve_scopes(func: ast.FunctionDef, fresh: Callable[[], str], bindings: Bindings) -> list[ast.Name]:
    shared = declared_global(func)
    unread = never_read(func, shared)
    probe = Resolver(fresh, Bindings(), {})
    probe.globals, probe.unread = shared, unread
    probe.visit_all(func.body)
    resolver = Resolver(fresh, bindings, loop_splits(func, probe.bindings), branch_splits(func, probe.bindings, shared))
    resolver.globals, resolver.unread = shared, unread
    resolver.visit_all(func.body)
    outside = parameters(func) | resolver.bound
    for n in resolver.reads:
        if n.id in resolver.caught and n.id not in outside:
            raise error_at(
                n, Code.UNRESOLVED_REFERENCE, f"the caught exception `{n.id}` exists only inside its `except` block"
            )
    return [n for n in resolver.reads if n.id not in outside]


def loop_splits(func: ast.FunctionDef, bindings: Bindings) -> dict[ast.For, set[str]]:
    loops = [n for n in walk(func) if isinstance(n, ast.For) and isinstance(n.target, ast.Name | ast.Tuple)]
    parents = parents_in(func) if loops else {}
    split: dict[ast.For, set[str]] = {}
    for name in sorted({x for loop in loops for x in bindings.targets(loop.target)} - parameters(func)):
        every = bindings.names_in([func], {name})
        for loop in loops:
            if name in bindings.targets(loop.target) and separable(loop, name, every, parents, bindings):
                split.setdefault(loop, set()).add(name)
    return split


def mentions(nodes: Iterable[ast.AST], name: str, bindings: Bindings) -> bool:
    return bool(bindings.names_in(nodes, {name}))


def starts_fresh(block: list[ast.stmt], name: str, bindings: Bindings) -> bool:
    first = next((s for s in block if mentions([s], name, bindings)), None)
    if not isinstance(first, ast.Assign | ast.AnnAssign):
        return False
    value = assigned_value(first)
    if value is None:
        return False
    targets = assigned_targets(first)
    direct = [t for t in targets if isinstance(t, ast.Name) and bindings.key(t) == name]
    return len(bindings.names_in(targets, {name})) == len(direct) > 0 and not mentions([value], name, bindings)


def leaf_blocks(s: ast.If, name: str, bindings: Bindings) -> list[list[ast.stmt]] | None:
    if mentions([s.test], name, bindings):
        return None
    leaves: list[list[ast.stmt]] = []
    for block in (s.body, s.orelse):
        if not mentions(block, name, bindings):
            continue
        at = [s for s in block if mentions([s], name, bindings)]
        nested = at[0] if len(at) == 1 and isinstance(at[0], ast.If) else None
        inner = leaf_blocks(nested, name, bindings) if nested is not None else None
        if nested is None and starts_fresh(block, name, bindings):
            inner = [block]
        if inner is None:
            return None
        leaves += inner
    return leaves


def branch_splits(func: ast.FunctionDef, bindings: Bindings, shared: frozenset[str]) -> dict[int, set[str]]:
    ifs = [n for n in walk(func) if isinstance(n, ast.If)]
    names = names_within(func) if ifs else []
    sites: dict[str, set[int]] = {}
    for n in names:
        sites.setdefault(bindings.key(n), set()).add(id(n))
    held = [(sum(1 for _ in walk(s)), s, {id(n) for n in walk(s)}) for s in ifs]
    split: dict[int, set[str]] = {}
    for name in sorted({bindings.key(n) for n in names if is_store(n)} - parameters(func) - shared):
        inside = [(size, s) for size, s, ids in held if sites[name] <= ids]
        leaves = leaf_blocks(min(inside, key=lambda pair: pair[0])[1], name, bindings) if inside else None
        for block in leaves if leaves is not None and len(leaves) > 1 else []:
            split.setdefault(id(block), set()).add(name)
    return split


class Substitute(Transformer):
    def __init__(self, free: list[ast.Name], constants: dict[str, ast.expr], placed: dict[ast.expr, str]) -> None:
        self.values = {id(n): constants[n.id] for n in free if n.id in constants}
        self.placed = placed

    def visit_Name(self, node: ast.Name) -> ast.expr:
        value = self.values.get(id(node))
        if value is None:
            return node
        made = placed(copied(value), node)
        self.placed[made] = node.id
        return made


def inline_value(e: ast.expr, constants: dict[str, ast.expr]) -> ast.expr:
    resolver = Resolver(lambda: "", Bindings(), {})
    resolver.visit(e)
    return Substitute(resolver.reads, constants, {}).visit(e)


def resolve_constants(values: dict[str, ast.expr]) -> dict[str, ast.expr]:
    resolved: dict[str, ast.expr] = {}
    for name, value in values.items():
        resolved[name] = inline_value(copied(value), resolved)
    return resolved


def local_names(func: ast.FunctionDef) -> set[str]:
    return parameters(func) | bound_in(func)[0]


def inline_constants(
    func: ast.FunctionDef, free: list[ast.Name], constants: dict[str, ast.expr]
) -> dict[ast.expr, str]:
    inliner = Substitute(free, constants, {})
    func.body = [inliner.visit(s) for s in func.body]
    return inliner.placed


def defined_before(values: dict[str, ast.expr], declared: dict[str, Constant], node: ast.stmt) -> dict[str, ast.expr]:
    return {name: value for name, value in values.items() if order_of(declared[name].value) < order_of(node)}


def inline_defaults(func: ast.FunctionDef, scope: dict[str, ast.expr]) -> None:
    func.args.defaults = [inline_value(d, scope) for d in func.args.defaults]
    func.args.kw_defaults = [d if d is None else inline_value(d, scope) for d in func.args.kw_defaults]


def inline_class_body(cls: ast.ClassDef, scope: dict[str, ast.expr]) -> None:
    for item in cls.body:
        if isinstance(item, ast.FunctionDef):
            inline_defaults(item, scope)
        elif isinstance(item, ast.AnnAssign) and (named := constant(item)) is not None:
            item.value = scope[named[0]] = inline_value(named[1].value, scope)


@dataclass
class Resolved:
    bindings: Bindings = field(default_factory=Bindings)
    free: dict[ast.FunctionDef, list[ast.Name]] = field(default_factory=dict)


def resolve_module(funcs: list[ast.FunctionDef], fresh: Callable[[], str], errors: Diagnostics) -> Resolved:
    resolved = Resolved()
    for func in funcs:
        if func not in errors.broken:
            with errors.within(func):
                resolved.free[func] = resolve_scopes(func, fresh, resolved.bindings)
    return resolved
