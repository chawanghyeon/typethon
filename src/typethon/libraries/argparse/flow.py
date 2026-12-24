import ast

from typethon.libraries.argparse.collect import Collected, Node
from typethon.libraries.argparse.values import FuncRef, Function
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.calls import called_name, method_call
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import named, owner_read
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import own_nodes, walk

PARSES = ("parse_args", "parse_known_args")
DROPPED = -1
Place = tuple[int, str]


class Flow:
    def __init__(self, tree: ast.Module, found: Collected) -> None:
        self.tree, self.found = tree, found
        self.named = {**found.functions, **functions_by_name(tree.body)}
        methods = [m for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body if isinstance(m, Function)]
        self.methods = {m.name: m for m in methods if [o.name for o in methods].count(m.name) == 1}
        self.scopes: list[ast.Module | Function] = [n for n in walk(tree) if isinstance(n, Function)]
        self.scopes.append(tree)
        self.held: dict[Place, int] = {}
        self.gives: dict[int, int] = {}
        self.roots = {id(root): i for i, root in enumerate(found.roots)}
        self.handled: list[tuple[Function, str, object]] = []
        self.handlers()
        count = -1
        while count != len(self.held) + len(self.gives):
            count = len(self.held) + len(self.gives)
            for scope in self.scopes:
                self.follow(scope)

    def handlers(self) -> None:
        parsers = [*enumerate(self.found.roots), *((DROPPED, parser) for parser in self.found.dropped)]
        for root, parser in parsers:
            for key, value, owner in defaults_within(parser):
                function = self.named.get(value.name)
                position = self.place_of(key)
                name = None if function is None else self.parameter(function, position)
                if function is not None and name is not None:
                    self.pass_on(function, position, root)
                    self.handled.append((function, name, owner))

    def place_of(self, key: str) -> int:
        for call in [n for n in walk(self.tree) if isinstance(n, ast.Call)]:
            place = own_place(call, key)
            if place is not None:
                return place
        return 0

    def parameter(self, function: Function, position: int) -> str | None:
        params = fixed_parameters(function.args)
        return params[position].arg if position < len(params) else None

    def pass_on(self, function: Function, position: int, root: int) -> None:
        name = self.parameter(function, position)
        if name is not None:
            self.held.setdefault((id(function), name), root)

    def parser(self, e: ast.expr, scope: ast.AST) -> Node | None:
        if not isinstance(e, ast.Name):
            return self.found.factories.get(called_name(e) or "")
        envs = [self.found.envs.get(id(node), {}) for node in (scope, self.tree)]
        return next((env[e.id] for env in envs if e.id in env), None)

    def root(self, e: ast.expr | None, scope: ast.AST) -> int | None:
        if isinstance(e, ast.Name):
            return self.held.get((id(scope), e.id), self.held.get((id(self.tree), e.id)))
        method = None if e is None else method_call(e)
        if method is not None and method[1].attr in PARSES:
            node = self.parser(method[1].value, scope)
            return None if node is None else self.roots.get(id(node.real), DROPPED)
        function = None if e is None else self.called(e)
        return None if function is None else self.gives.get(id(function))

    def called(self, e: ast.expr) -> Function | None:
        method = method_call(e)
        return self.methods.get(method[1].attr) if method is not None else self.named.get(called_name(e) or "")

    def follow(self, scope: ast.Module | Function) -> None:
        for node in own_nodes(scope):
            if isinstance(node, ast.Assign | ast.AnnAssign):
                self.stored(node, scope)
            elif isinstance(node, ast.Return) and (root := self.root(node.value, scope)) is not None:
                self.gives.setdefault(id(scope), root)
            elif isinstance(node, ast.Call):
                self.passed(node, scope)

    def stored(self, node: ast.Assign | ast.AnnAssign, scope: ast.AST) -> None:
        target, root = assigned_target(node), self.root(node.value, scope)
        first = target.elts[0] if isinstance(target, ast.Tuple) and target.elts else target
        if root is not None and isinstance(first, ast.Name):
            self.held.setdefault((id(scope), first.id), root)

    def passed(self, node: ast.Call, scope: ast.AST) -> None:
        for function, position, value in self.namespaces(node, scope):
            root = self.root(value, scope)
            assert root is not None
            self.pass_on(function, position, root)

    def namespaces(self, node: ast.Call, scope: ast.AST) -> list[tuple[Function, int, ast.expr]]:
        function = self.called(node)
        if function is None:
            return []
        names = [p.arg for p in fixed_parameters(function.args)]
        skipped = 1 if method_call(node) is not None and names[:1] == ["self"] else 0
        given = [(i + skipped, a) for i, a in enumerate(node.args)]
        given += [(names.index(kw.arg), kw.value) for kw in node.keywords if kw.arg in names]
        return [(function, position, value) for position, value in given if self.root(value, scope) is not None]


def own_place(call: ast.Call, key: str) -> int | None:
    owner = owner_read(call.func, key)
    return None if owner is None else next((i for i, a in enumerate(call.args) if named(a, (owner.id,))), None)


def defaults_within(parser: object) -> list[tuple[str, FuncRef, object]]:
    found = [(k, v, parser) for k, v in vars(parser)["_defaults"].items() if isinstance(v, FuncRef)]
    for action in vars(parser)["_actions"]:
        children = vars(action).get("_name_parser_map", {})
        found += [ref for child in children.values() for ref in defaults_within(child)]
    return found
