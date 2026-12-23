import ast
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from functools import reduce

from typethon.diagnostics.errors import CompileError, Diagnostics
from typethon.libraries.re.patterns import Operation, Patterns, Registry, binds
from typethon.middle.types import without_none
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.arguments import by_position
from typethon.syntax.astutil import (
    decorated_by,
    defines,
    every_arg,
    is_none,
    is_not,
    keyword_defaults,
    keyword_items,
    may_fall_off,
    named,
    own_nodes,
    positional_defaults,
    read_names,
    starred,
    tests_membership,
    without_names,
)
from typethon.syntax.scopes import Comprehension, binder_name, comprehension_items, global_names
from typethon.syntax.walk import Visitor, walk

FIRST = ("match", "search", "fullmatch")
KEEPING = ("iter", "list", "reversed", "sorted", "tuple")
IN_TURN = (*KEEPING, "all", "any", "enumerate", "filter", "frozenset", "map", "max", "min", "next", "set", "sum", "zip")
TAKING = ("extend", "join", "update")
MEASURING = ("bool", "len")
FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class Shape:
    pids: frozenset[int]
    many: bool = False


NOTHING = Shape(frozenset())
Env = dict[str, Shape]
Record = dict[str, Shape | None]
Given = dict[tuple[str, str], Shape]


def joined(a: Shape | None, b: Shape | None) -> Shape | None:
    if a is None or b is None or (a.pids and b.pids and a.many != b.many):
        return None
    return Shape(a.pids | b.pids, a.many or b.many)


def merged(a: Env, b: Env) -> Env:
    return without_none({name: joined(a[name], b[name]) for name in a.keys() & b.keys()})


def in_turn(n: ast.AST) -> list[ast.expr]:
    if isinstance(n, ast.For | ast.AsyncFor | ast.comprehension):
        return [n.iter]
    if isinstance(n, ast.Call):
        taken = named(n.func, IN_TURN) or (isinstance(n.func, ast.Attribute) and n.func.attr in TAKING)
        return n.args if taken else []
    if isinstance(n, ast.List | ast.Set | ast.Tuple):
        return [x.value for x in n.elts if isinstance(x, ast.Starred)]
    if isinstance(n, ast.expr) and tests_membership(n):
        return n.comparators
    if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Tuple) and starred(n.targets[0].elts):
        return [n.value]
    return [n.value] if isinstance(n, ast.YieldFrom) else []


def tested_values(n: ast.AST) -> list[ast.expr]:
    if isinstance(n, ast.If | ast.While | ast.IfExp):
        return [n.test]
    if isinstance(n, ast.UnaryOp):
        return [n.operand]
    if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load):
        return [n.value]
    if isinstance(n, ast.Call) and named(n.func, MEASURING):
        return n.args
    return n.values if isinstance(n, ast.BoolOp) else []


def loose_names(tree: ast.AST, attributes: bool) -> set[str]:
    nodes = list(walk(tree))
    read = {e for n in nodes for e in [*in_turn(n), *tested_values(n)]}
    if attributes:
        read |= {n.value for n in nodes if isinstance(n, ast.Attribute)}
    return {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n not in read}


def function_owners(tree: ast.Module) -> dict[str, list[tuple[FunctionNode, int]]]:
    nodes = list(walk(tree))
    held = {s for c in nodes if isinstance(c, ast.ClassDef) for s in c.body}
    owners: dict[str, list[tuple[FunctionNode, int]]] = {}
    for n in nodes:
        if isinstance(n, FunctionNode) and not n.name.startswith("__"):
            receiver = n in held and not decorated_by(n, "staticmethod")
            owners.setdefault(n.name, []).append((n, int(receiver)))
    return owners


class MatchFlow(Patterns, Visitor):
    def __init__(self, tree: ast.Module, registry: Registry, given: Given) -> None:
        super().__init__(tree, Diagnostics(), registry)
        self.tree = tree
        self.given = given
        self.shapes: dict[ast.AST, Shape] = {}
        self.env: Env = {}
        self.seen: set[str] = set()
        self.records: list[Record] = []
        self.loose = loose_names(tree, attributes=False)
        self.shared = self.declared | global_names(walk(tree), ast.Nonlocal)
        self.owners = function_owners(tree)
        self.sites: dict[tuple[str, str], Shape | None] = {}
        self.escaped: set[str] = set()
        self.placed_calls: set[ast.AST] = set()
        self.replacing: dict[ast.AST, Shape] = {}

    def run(self) -> Given:
        self.enter(own_nodes(self.tree), [])
        self.block(self.tree.body, {})
        return {
            key: shape
            for key, shape in self.sites.items()
            if shape is not None and shape.pids and key[0] not in self.escaped
        }

    def operation(self, e: ast.Call) -> Operation | None:
        try:
            return self.operation_of(e)
        except CompileError:
            return None

    def shape(self, e: ast.expr) -> Shape | None:
        if isinstance(e, ast.Name):
            return self.env.get(e.id)
        if isinstance(e, ast.NamedExpr):
            return self.shape(e.value)
        if isinstance(e, ast.IfExp | ast.BoolOp):
            parts = [e.body, e.orelse] if isinstance(e, ast.IfExp) else e.values
            return reduce(joined, map(self.shape, parts))
        if isinstance(e, ast.Subscript):
            return None if isinstance(e.slice, ast.Slice) else self.item_of(e.value)
        if isinstance(e, ast.Call):
            return self.call_shape(e)
        return NOTHING if is_none(e) else None

    def item_of(self, e: ast.expr) -> Shape | None:
        held = self.shape(e)
        return Shape(held.pids) if held is not None and held.many else None

    def call_shape(self, e: ast.Call) -> Shape | None:
        if isinstance(e.func, ast.Name) and e.args and self.binding(e.func.id) is None:
            if e.func.id == "next":
                return reduce(joined, map(self.shape, e.args[1:]), self.item_of(e.args[0]))
            held = self.shape(e.args[0]) if e.func.id in KEEPING else None
            return held if held is not None and held.many else None
        found = self.operation(e)
        if found is None or found.name not in (*FIRST, "finditer"):
            return None
        return Shape(frozenset({found.pid}), found.name == "finditer")

    def items(self, target: ast.expr, source: ast.expr) -> Env:
        if isinstance(target, ast.Name):
            item = self.item_of(source)
            return {} if item is None else {target.id: item}
        if not isinstance(target, ast.Tuple) or len(target.elts) != 2:
            return {}
        if isinstance(source, ast.Call) and named(source.func, ("enumerate",)) and source.args:
            return self.items(target.elts[1], source.args[0])
        return {}

    def note(self, e: ast.expr) -> None:
        found = self.shape(e)
        if found is not None and found.pids and not found.many:
            self.shapes[e] = found

    def bind(self, name: str, shape: Shape | None) -> None:
        if name in self.shared or (shape is not None and shape.many and name in self.loose):
            shape = None
        self.env.pop(name, None)
        if shape is not None:
            self.env[name] = shape
        self.seen.add(name)
        for record in self.records:
            record[name] = joined(record[name], shape) if name in record else shape

    def store(self, target: ast.expr, shape: Shape | None) -> None:
        if isinstance(target, ast.Name):
            self.bind(target.id, shape)
        else:
            self.visit(target)

    def reference(self, node: ast.AST, name: str) -> None:
        if name in self.owners and node not in self.placed_calls:
            self.escaped.add(name)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            self.reference(node, node.id)
        else:
            self.bind(node.id, None)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.visit(node.value)
        self.reference(node, node.attr)
        self.note(node.value)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        self.generic_visit(node)
        self.note(node.value)

    def visit_Call(self, node: ast.Call) -> None:
        found = self.operation(node)
        if found is not None and found.name in ("sub", "subn"):
            self.replaced_by(found.args["repl"], Shape(frozenset({found.pid})))
        self.placed_calls.add(node.func)
        self.generic_visit(node)
        name, keywords = last_name(node.func), keyword_items(node.keywords)
        if name is None or name not in self.owners:
            return
        if keywords is None or starred(node.args):
            self.escaped.add(name)
            return
        shapes = {key: self.shape(value) for key, value in keywords.items()}
        self.passed(name, [self.shape(a) for a in node.args], shapes)

    def replaced_by(self, repl: ast.expr, shape: Shape) -> None:
        name = last_name(repl)
        if isinstance(repl, ast.Lambda):
            self.replacing[repl] = shape
        elif name is not None and name in self.owners:
            self.placed_calls.add(repl)
            self.passed(name, [shape], {})

    def passed(self, name: str, args: list[Shape | None], keywords: Record) -> None:
        for function, receivers in self.owners[name]:
            positional = positional_defaults(function.args)[receivers:]
            given = by_position(positional, args) | keywords
            for a, default in [*positional, *keyword_defaults(function.args)]:
                missing = NOTHING if default is not None and is_none(default) else None
                shape, key = given.get(a.arg, missing), (name, a.arg)
                self.sites[key] = joined(self.sites[key], shape) if key in self.sites else shape

    def inner(self, node: FunctionNode | ast.Lambda, known: Env, body: Iterable[ast.AST]) -> None:
        outer, saved = self.frames[-1], (self.env, self.seen, self.records)
        params = [a.arg for a in [*node.args.posonlyargs, *every_arg(node)]]
        frame = self.enter(own_nodes(node), params)
        self.env = {
            name: shape
            for name, shape in self.env.items()
            if name not in frame.names and (name in outer.single or name not in outer.names)
        }
        self.seen, self.records = set(), []
        for name in params:
            self.bind(name, known.get(name))
        for part in body:
            self.visit(part)
        self.frames.pop()
        self.env, self.seen, self.records = saved

    def visit_FunctionDef(self, node: FunctionNode) -> None:
        self.bind(node.name, None)
        for part in [*node.decorator_list, node.args]:
            self.visit(part)
        known = {param: shape for (name, param), shape in self.given.items() if name == node.name}
        self.inner(node, known, node.body)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda) -> None:
        shape = self.replacing.get(node)
        self.visit(node.args)
        self.inner(node, {a.arg: shape for a in node.args.args[:1]} if shape is not None else {}, [node.body])

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.bind(node.name, None)
        for s in node.body:
            if defines(s):
                self.visit(s)

    def visit_Assign(self, node: ast.Assign) -> None:
        self.visit(node.value)
        shape = self.shape(node.value)
        for target in node.targets:
            self.store(target, shape)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self.visit(node.value)
        self.store(node.target, NOTHING if node.value is None else self.shape(node.value))

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self.visit(node.value)
        self.bind(node.target.id, self.shape(node.value))

    def block(self, body: Iterable[ast.stmt], env: Env) -> Env | None:
        stmts = list(body)
        self.env = dict(env)
        for s in stmts:
            self.visit(s)
        return self.env if may_fall_off(stmts) else None

    def join(self, outs: Iterable[Env | None]) -> None:
        live = [out for out in outs if out is not None]
        self.env = reduce(merged, live) if live else {}

    def tested(self, test: ast.expr) -> tuple[Env, Env]:
        if is_not(test):
            yes, no = self.tested(test.operand)
            return no, yes
        if not isinstance(test, ast.BoolOp):
            self.visit(test)
            return dict(self.env), dict(self.env)
        every = isinstance(test.op, ast.And)
        ended: list[Env] = []
        for value in test.values:
            yes, no = self.tested(value)
            self.env = yes if every else no
            ended.append(no if every else yes)
        through, stopped = dict(self.env), reduce(merged, ended)
        return (through, stopped) if every else (stopped, through)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        self.join(self.tested(node))

    def visit_IfExp(self, node: ast.IfExp) -> None:
        yes, no = self.tested(node.test)
        self.join([self.after(node.body, yes), self.after(node.orelse, no)])

    def after(self, e: ast.expr, env: Env) -> Env:
        self.env = env
        self.visit(e)
        return self.env

    def visit_If(self, node: ast.If) -> None:
        yes, no = self.tested(node.test)
        self.join([self.block(node.body, yes), self.block(node.orelse, no)])

    def recorded(self, run: Callable[[Callable[[], Env]], None]) -> None:
        before, seen, record = dict(self.env), set(self.seen), Record()
        self.records.append(record)

        def so_far() -> Env:
            out = dict(before)
            for name, found in record.items():
                shape = joined(before.get(name), found) if name in seen else found
                out.pop(name, None)
                if shape is not None:
                    out[name] = shape
            return out

        run(so_far)
        self.records.pop()

    def looped_items(self, node: ast.For | ast.AsyncFor | ast.comprehension) -> Env:
        self.visit(node.iter)
        return self.items(node.target, node.iter)

    def visit_For(self, node: ast.For | ast.AsyncFor) -> None:
        found = self.looped_items(node)

        def once() -> None:
            for name in read_names(node.target):
                self.bind(name, found.get(name))
            self.block(node.body, self.env)

        self.looped(node, once)

    visit_AsyncFor = visit_For

    def visit_While(self, node: ast.While) -> None:
        self.looped(node, lambda: self.block(node.body, self.tested(node.test)[0]))

    def looped(self, node: ast.For | ast.AsyncFor | ast.While, once: Callable[[], object]) -> None:
        inside = {name for n in walk(node) for name in binds(n)}

        def run(so_far: Callable[[], Env]) -> None:
            self.env = without_names(self.env, inside)
            once()
            self.env = so_far()

        self.recorded(run)
        self.block(node.orelse, self.env)

    def visit_Try(self, node: ast.Try | ast.TryStar) -> None:
        def run(so_far: Callable[[], Env]) -> None:
            done = self.block(node.body, self.env)
            early = so_far()
            outs = [done if done is None else self.block(node.orelse, done)]
            for handler in node.handlers:
                self.env = dict(early)
                if handler.name is not None:
                    self.bind(handler.name, None)
                outs.append(self.block(handler.body, self.env))
            self.join(outs)
            if node.finalbody:
                self.block(node.finalbody, so_far())

        self.recorded(run)

    visit_TryStar = visit_Try

    def visit_With(self, node: ast.With | ast.AsyncWith) -> None:
        def run(so_far: Callable[[], Env]) -> None:
            for item in node.items:
                self.visit(item)
            self.block(node.body, self.env)
            self.env = so_far()

        self.recorded(run)

    visit_AsyncWith = visit_With

    def visit_Match(self, node: ast.Match) -> None:
        self.visit(node.subject)
        for name in walrus_names(c.guard for c in node.cases if c.guard is not None):
            self.bind(name, None)
        start = dict(self.env)
        outs: list[Env | None] = [start]
        for case in node.cases:
            self.env = dict(start)
            self.visit(case.pattern)
            yes = dict(self.env) if case.guard is None else self.tested(case.guard)[0]
            outs.append(self.block(case.body, yes))
        self.join(outs)

    def visit_MatchAs(self, node: ast.MatchAs | ast.MatchStar | ast.MatchMapping) -> None:
        self.generic_visit(node)
        name = binder_name(node)
        if name is not None:
            self.bind(name, None)

    visit_MatchStar = visit_MatchMapping = visit_MatchAs

    def comprehension(self, node: Comprehension) -> None:
        inside = walrus_names([node])
        for name in inside:
            self.bind(name, None)
        saved = dict(self.env)
        for g in node.generators:
            found = self.looped_items(g)
            self.env = without_names(self.env, read_names(g.target)) | found
            for test in g.ifs:
                self.env = self.tested(test)[0]
        for part in comprehension_items(node):
            self.visit(part)
        self.env = without_names(saved, inside)

    visit_ListComp = visit_SetComp = visit_GeneratorExp = visit_DictComp = comprehension


def walrus_names(nodes: Iterable[ast.AST]) -> Collection[str]:
    return {n.target.id for node in nodes for n in walk(node) if isinstance(n, ast.NamedExpr)}


def match_shapes(tree: ast.Module, registry: Registry) -> dict[ast.AST, Shape]:
    given: Given = {}
    while True:
        flow = MatchFlow(tree, registry, given)
        found = flow.run()
        if found == given:
            return flow.shapes
        given = found
