import ast

from typethon.libraries.argparse.collect import Collected, Node
from typethon.libraries.argparse.values import FuncRef, Function
from typethon.syntax.annotation_parts import generic_name, present_members, subscripts
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.calls import called_name, called_on, keyword_values, method_call
from typethon.syntax.declarations import annotated_fields, classes_by_name, field_name, functions_by_name
from typethon.syntax.expressions import leaves, named, owner_read
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import own_nodes, walk

OWN = "own"
PARSES = ("parse_args", "parse_known_args")
DROPPED = -1
Place = tuple[int, str]


class Flow:
    def __init__(self, tree: ast.Module, found: Collected) -> None:
        self.tree, self.found = tree, found
        self.named = {**found.functions, **functions_by_name(tree.body)}
        self.classes = classes_by_name(tree.body)
        methods = [m for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body if isinstance(m, Function)]
        self.methods = {m.name: m for m in methods if [o.name for o in methods].count(m.name) == 1}
        self.scopes: list[ast.Module | Function] = [n for n in walk(tree) if isinstance(n, Function)]
        self.scopes.append(tree)
        self.held: dict[Place, int] = {}
        self.gives: dict[int, int] = {}
        self.roots = {id(root): i for i, root in enumerate(found.roots)}
        self.given: set[Place] = set()
        self.tables: dict[Place, list[Function]] = {}
        self.handled: list[tuple[Function, str, object]] = []
        self.handlers()
        for scope in reversed(self.scopes):
            self.keep_tables(scope)
        count = -1
        while count != len(self.held) + len(self.gives):
            count = len(self.held) + len(self.gives)
            for scope in self.scopes:
                self.follow(scope)
        self.others = {place for scope in self.scopes for place in self.other_values(scope)}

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
            self.given.add((id(function), name))
            self.held.setdefault((id(function), name), root)

    def parser(self, e: ast.expr, scope: ast.AST) -> Node | None:
        if not isinstance(e, ast.Name):
            return self.found.made_by(e)
        own, around = [self.found.envs.get(id(node), {}) for node in (scope, self.tree)]
        if e.id in own or e.id not in around:
            return own.get(e.id)
        return None if isinstance(scope, Function) and e.id in bound_names(scope) else around[e.id]

    def hands(self, call: ast.Call, scope: ast.AST) -> bool:
        changed = False
        for function, position, value in self.passes(call, scope):
            name, node = self.parameter(function, position), self.parser(value, scope)
            if name is not None and node is not None and node.kind in ("parser", OWN):
                changed = self.hand(function, name, node) or changed
        return changed

    def hand(self, function: Function, name: str, node: Node) -> bool:
        env = self.found.envs.setdefault(id(function), {})
        held = env.get(name)
        same = node.kind != OWN and (held is None or held.real is node.real)
        if held is not None and (held.kind == OWN or same):
            return False
        env[name] = node if same else Node(OWN, name, node.root)
        self.found.handed.add((id(function), name))
        return True

    def root(self, e: ast.expr | None, scope: ast.AST) -> int | None:
        if isinstance(e, ast.Name):
            return self.held.get((id(scope), e.id), self.held.get((id(self.tree), e.id)))
        method = None if e is None else method_call(e)
        if method is not None and method[1].attr in PARSES:
            node = self.parser(method[1].value, scope)
            return None if node is None else self.roots.get(id(node.real), DROPPED)
        gives = [] if e is None else [self.gives.get(id(function)) for function in self.called(e, scope)]
        return next((root for root in gives if root is not None), None)

    def called(self, e: ast.expr, scope: ast.AST) -> list[Function]:
        return self.functions(e.func, scope) if isinstance(e, ast.Call) else []

    def functions(self, e: ast.expr, scope: ast.AST) -> list[Function]:
        if isinstance(e, ast.Name):
            named = [self.named[e.id]] if e.id in self.named else self.tables.get((id(self.tree), e.id), [])
            return self.tables.get((id(scope), e.id)) or named
        if isinstance(e, ast.Attribute):
            return [self.methods[e.attr]] if e.attr in self.methods else []
        if isinstance(e, ast.Dict):
            return [function for value in e.values for function in self.functions(value, scope)]
        looked = e.value if isinstance(e, ast.Subscript) else called_on(e, "get")
        return self.functions(looked, scope) if isinstance(looked, ast.Name | ast.Dict) else []

    def keep_tables(self, scope: ast.Module | Function) -> None:
        for node in own_nodes(scope):
            target = assigned_target(node) if isinstance(node, ast.Assign | ast.AnnAssign) else None
            value = node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None
            if isinstance(target, ast.Name) and value is not None and not isinstance(value, ast.Name):
                self.tables.setdefault((id(scope), target.id), []).extend(self.functions(value, scope))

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
        return [given for given in self.passes(node, scope) if self.root(given[2], scope) is not None]

    def passes(self, node: ast.Call, scope: ast.AST) -> list[tuple[Function, int, ast.expr]]:
        found = []
        for function in self.called(node, scope):
            names = [p.arg for p in fixed_parameters(function.args)]
            bound = method_call(node) is not None and names[:1] in (["self"], ["cls"])
            skipped = 1 if bound else 0
            given = [(i + skipped, a) for i, a in enumerate(node.args)]
            given += [(names.index(kw.arg), kw.value) for kw in node.keywords if kw.arg in names]
            found += [(function, position, value) for position, value in given]
        return found

    def other_values(self, scope: ast.Module | Function) -> list[Place]:
        calls = [node for node in own_nodes(scope) if isinstance(node, ast.Call)]
        passed = [given for node in calls for given in self.passes(node, scope)]
        others = [(f, i) for f, i, value in passed if self.root(value, scope) is None]
        return [(id(f), name) for f, i in others if (name := self.parameter(f, i)) is not None]

    def only_given(self, function: ast.AST, name: str) -> bool:
        place = (id(function), name)
        return place in self.given and place not in self.others

    def reads_command_line(self, function: ast.AST, name: str) -> bool:
        parses = [node for node in own_nodes(function) if isinstance(node, ast.Call) and named_first(node, name)]
        return any(self.root(node, function) == DROPPED for node in parses)

    def asks(self, node: ast.AST, scope: ast.AST) -> list[tuple[ast.expr | None, ast.expr | None]]:
        if isinstance(node, ast.AnnAssign):
            return [(node.annotation, node.value)]
        if isinstance(node, ast.Return) and isinstance(scope, Function):
            return [(scope.returns, node.value)]
        if not isinstance(node, ast.Call):
            return []
        made = self.classes.get(called_name(node) or "")
        if made is None:
            taken = [(fixed_parameters(f.args), i, value) for f, i, value in self.passes(node, scope)]
            return [(params[i].annotation, value) for params, i, value in taken if i < len(params)]
        types = types_taken(made)
        given = [*zip(types, [] if made.bases else node.args, strict=False), *keyword_values(node).items()]
        return [(types.get(name), value) for name, value in given]

    def asked_literals(self) -> dict[tuple[int, str], list[set[object]]]:
        found: dict[tuple[int, str], list[set[object]]] = {}
        places = [(place, scope) for scope in self.scopes for n in own_nodes(scope) for place in self.asks(n, scope)]
        for (annotation, value), scope in places:
            held = literal_values(annotation)
            for e in outcomes(value) if held and value is not None else []:
                root = self.root(e.value, scope) if isinstance(e, ast.Attribute) else None
                if isinstance(e, ast.Attribute) and root is not None:
                    found.setdefault((root, e.attr), []).append(held)
        return found


def types_taken(cls: ast.ClassDef) -> dict[str, ast.expr | None]:
    init = functions_by_name(cls.body).get("__init__")
    if init is None:
        return {field_name(f): f.annotation for f in annotated_fields(cls)}
    return {p.arg: p.annotation for p in fixed_parameters(init.args)[1:]}


def literal_values(annotation: ast.expr | None) -> set[object]:
    members = present_members(annotation)
    if any(generic_name(m) != "Literal" for m in members):
        return set()
    parts = [part for m in members if isinstance(m, ast.Subscript) for part in subscripts(m)]
    return {part.value for part in parts if isinstance(part, ast.Constant)}


def outcomes(e: ast.expr) -> list[ast.expr]:
    parts = e.values if isinstance(e, ast.BoolOp) else leaves(e) if isinstance(e, ast.IfExp) else []
    return [found for part in parts for found in outcomes(part)] or [e]


def hand_parsers(tree: ast.Module, found: Collected) -> None:
    changed = True
    while changed:
        flow = Flow(tree, found)
        calls = [(n, scope) for scope in flow.scopes for n in own_nodes(scope) if isinstance(n, ast.Call)]
        changed = any([flow.hands(call, scope) for call, scope in calls])


def named_first(call: ast.Call, name: str) -> bool:
    parses = isinstance(call.func, ast.Attribute) and call.func.attr in PARSES
    return parses and named(call.args[0] if call.args else None, (name,))


def own_place(call: ast.Call, key: str) -> int | None:
    owner = owner_read(call.func, key)
    return None if owner is None else next((i for i, a in enumerate(call.args) if named(a, (owner.id,))), None)


def defaults_within(parser: object) -> list[tuple[str, FuncRef, object]]:
    found = [(k, v, parser) for k, v in vars(parser)["_defaults"].items() if isinstance(v, FuncRef)]
    for action in vars(parser)["_actions"]:
        children = vars(action).get("_name_parser_map", {})
        found += [ref for child in children.values() for ref in defaults_within(child)]
    return found
