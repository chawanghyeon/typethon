import ast
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field

from typethon.libraries.fastapi.names import intrinsic_call
from typethon.libraries.fastapi.params import Function, Unit
from typethon.syntax.arguments import Bound, Parameters, bind
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, is_method, sole_argument
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import int_literal, is_place, named
from typethon.syntax.flow import falls_through, has_yield
from typethon.syntax.names import attributes_in, names_of, read_as, read_names
from typethon.syntax.new_nodes import assigning, loaded, store_name
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import OwnStatements, assigned_name, assigned_target, replaced_in, undocumented
from typethon.syntax.walk import Transformer, Visitor, copied, own_nodes, parents_in, walk

COLLECTED = "$stream_response"
HELD = "$stream_held"
EVENTS = "$stream_events"
CHUNK = "$chunk"
ALLOWED_USES = ("headers", "status_code", "media_type", "set_cookie", "delete_cookie")
IMPURE = (
    ast.Call,
    ast.Await,
    ast.Yield,
    ast.YieldFrom,
    ast.NamedExpr,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)
ASYNC_ITERATORS = ("AsyncIterator", "AsyncGenerator", "AsyncIterable")


def collected(
    content: ast.expr, rest: Sequence[ast.expr], waits: bool, node: ast.Call, ping: int | None = None
) -> ast.Call:
    chunk = store_name(CHUNK, node)
    part = intrinsic_call("encoded", [loaded(CHUNK, node)], node)
    items = placed(ast.ListComp(part, [ast.comprehension(chunk, content, [], int(waits))]), node)
    join = placed(ast.Attribute(placed(ast.Constant(b""), node), "join", ast.Load()), node)
    return headed(placed(ast.Call(join, [items], []), node), rest, ping, node)


def headed(body: ast.expr, rest: Sequence[ast.expr], ping: int | None, at: ast.AST) -> ast.Call:
    if ping is None:
        return placed(ast.Call(loaded(COLLECTED, at), [body, *rest], []), at)
    return placed(ast.Call(loaded(EVENTS, at), [body, *rest, placed(ast.Constant(ping), at)], []), at)


@dataclass(frozen=True)
class Live:
    content: ast.expr
    rest: list[ast.expr]
    waits: bool
    made: ast.expr | None = None
    ping: int | None = None


def joined_items(body: ast.expr) -> ast.comprehension | None:
    items = sole_argument(body) if isinstance(body, ast.Call) and is_method(body, "join") else None
    if not isinstance(items, ast.ListComp) or len(items.generators) != 1:
        return None
    gen = items.generators[0]
    return gen if isinstance(gen.target, ast.Name) and gen.target.id == CHUNK else None


def held_parts(value: ast.Call) -> Live | None:
    made, source, waits = value.args
    return Live(source, [], isinstance(waits, ast.Constant) and bool(waits.value), made)


def live_parts(value: ast.expr | None) -> Live | None:
    if isinstance(value, ast.Call) and called_name(value) == HELD and len(value.args) == 3:
        return held_parts(value)
    name = called_name(value) if isinstance(value, ast.Call) else None
    if not isinstance(value, ast.Call) or value.keywords or len(value.args) != {COLLECTED: 4, EVENTS: 5}.get(name):
        return None
    gen = joined_items(value.args[0])
    ping = value.args[4] if name == EVENTS else None
    given = None if ping is None else int_literal(ping)
    return None if gen is None else Live(gen.iter, value.args[1:4], bool(gen.is_async), None, given)


def streams_here(node: ast.Return) -> bool:
    return live_parts(node.value) is not None


class Scan(Visitor):
    def __init__(self, wanted: Callable[[ast.Return], bool] = streams_here) -> None:
        self.wanted = wanted
        self.guard = 0
        self.loop = 0
        self.found: list[tuple[ast.Return, bool, bool]] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        return None

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        return None

    def visit_Lambda(self, node: ast.Lambda) -> None:
        return None

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        return None

    def visit_Return(self, node: ast.Return) -> None:
        if self.wanted(node):
            self.found.append((node, self.guard > 0, self.loop > 0))

    def nested(self, node: ast.AST, guard: int, loop: int) -> None:
        self.guard += guard
        self.loop += loop
        self.generic_visit(node)
        self.guard -= guard
        self.loop -= loop

    def visit_Try(self, node: ast.Try) -> None:
        self.nested(node, 1, 0)

    def visit_With(self, node: ast.With) -> None:
        self.nested(node, 1, 0)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self.nested(node, 1, 0)

    def visit_For(self, node: ast.For) -> None:
        self.nested(node, 0, 1)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.nested(node, 0, 1)

    def visit_While(self, node: ast.While) -> None:
        self.nested(node, 0, 1)


@dataclass
class Placement:
    inline: set[ast.Return] = field(default_factory=set)
    wrapped: ast.Return | None = None

    def streams(self) -> bool:
        return bool(self.inline) or self.wrapped is not None


def placement_of(body: list[ast.stmt], live: bool) -> Placement:
    scan = Scan()
    for stmt in body if live else []:
        scan.visit(stmt)
    guarded = [(node, looped) for node, guard, looped in scan.found if guard]
    wrapped = guarded[0][0] if len(guarded) == 1 and not guarded[0][1] else None
    return Placement({node for node, guard, _ in scan.found if not guard}, wrapped)


def head_of(live: Live, at: ast.AST) -> ast.Call:
    return headed(placed(ast.Constant(b""), at), live.rest, live.ping, at)


def waited(e: ast.expr, at: ast.AST) -> ast.stmt:
    return placed(ast.Expr(placed(ast.Await(e), at)), at)


def pouring(live: Live, source: ast.expr, made: ast.expr, request: str, at: ast.AST) -> list[ast.stmt]:
    def call(name: str, *more: ast.expr) -> ast.Call:
        return intrinsic_call(name, [loaded(request, at), *more], at)

    send = placed(ast.Expr(call("send", made)), at)
    chunk = store_name(CHUNK, at)
    put = waited(call("stream_put", intrinsic_call("encoded", [loaded(CHUNK, at)], at)), at)
    kind = ast.AsyncFor if live.waits else ast.For
    opened = [waited(call("stream_open"), at)]
    if live.ping is not None:
        opened.append(placed(ast.Expr(call("stream_ping", placed(ast.Constant(live.ping), at))), at))
    body = [*opened, placed(kind(chunk, source, [put], []), at), waited(call("stream_end"), at)]
    leave = placed(ast.ExceptHandler(loaded("CancelledError", at), None, [placed(ast.Pass(), at)]), at)
    return [send, placed(ast.Try(body, [leave], [], []), at), placed(ast.Return(None), at)]


def source_of(live: Live, name: str, at: ast.AST) -> tuple[list[ast.stmt], ast.expr]:
    if is_place(live.content):
        return [], live.content
    return [assigning(name, live.content, live.content)], loaded(name, at)


def expansion(live: Live, n: int, request: str, wrap: bool, at: ast.AST) -> tuple[list[ast.stmt], list[ast.stmt]]:
    first, source = source_of(live, f"$source{n}", at)
    made = live.made
    if made is None:
        first.append(assigning(f"$made{n}", head_of(live, at), at))
        made = loaded(f"$made{n}", at)
    pour = pouring(live, source, made, request, at)
    if wrap:
        return [*first, placed(ast.Break(), at)], pour
    return [*first, *pour], []


def poured_after(body: list[ast.stmt], pour: list[ast.stmt], at: ast.AST) -> list[ast.stmt]:
    tail = [placed(ast.Return(None), at)] if falls_through(body) else []
    loop = placed(ast.While(placed(ast.Constant(True), at), [*body, *tail], []), at)
    return [loop, *pour]


def asynced(node: Function) -> ast.AsyncFunctionDef:
    if isinstance(node, ast.AsyncFunctionDef):
        return node
    return placed(ast.AsyncFunctionDef(**{name: getattr(node, name) for name in node._fields}), node)


def makes_async_generator(node: ast.AST | None) -> bool:
    return isinstance(node, ast.AsyncFunctionDef) and has_yield(own_nodes(node))


def nested_functions(stack: list[Function], name: str) -> list[Function]:
    found = (f.get(name) for f in (functions_by_name(walk(f)) for f in reversed(stack)))
    return [n for n in found if n is not None][:1]


def methods_named(unit: Unit, name: str) -> list[Function]:
    found = (functions_by_name(d.body).get(name) for d in unit.defs.values() if isinstance(d, ast.ClassDef))
    return [m for m in found if m is not None]


def asynchronous_annotation(annotation: ast.expr | None) -> bool:
    names = set() if annotation is None else read_names(annotation) | attributes_in(annotation)
    return bool(names & set(ASYNC_ITERATORS))


def called_functions(call: ast.Call, unit: Unit, stack: list[Function]) -> list[Function]:
    if isinstance(call.func, ast.Attribute):
        return methods_named(unit, call.func.attr)
    name = called_name(call) or ""
    inside = nested_functions(stack, name)
    top = unit.defs.get(name)
    return inside or ([top] if isinstance(top, ast.FunctionDef | ast.AsyncFunctionDef) else [])


def variable_makes_async(name: str, unit: Unit, stack: list[Function]) -> bool:
    for n in walk(stack[-1]) if stack else []:
        if isinstance(n, ast.arg) and n.arg == name and asynchronous_annotation(n.annotation):
            return True
        if isinstance(n, ast.Assign | ast.AnnAssign) and named(assigned_target(n), (name,)):
            written = n.annotation if isinstance(n, ast.AnnAssign) else None
            told = asynchronous_annotation(written)
            return told or (not isinstance(n.value, ast.Name) and makes_async(n.value, unit, stack))
    return False


def makes_async(content: ast.expr | None, unit: Unit, stack: list[Function]) -> bool:
    if isinstance(content, ast.GeneratorExp):
        return any(g.is_async for g in content.generators)
    if isinstance(content, ast.Name):
        return variable_makes_async(content.id, unit, stack)
    if isinstance(content, ast.Call):
        kinds = [makes_async_generator(f) for f in called_functions(content, unit, stack)]
        return bool(kinds) and all(kinds)
    return False


def returned_streams(body: list[ast.stmt], wanted: Callable[[ast.Return], bool]) -> list[tuple[ast.Return, bool, bool]]:
    scan = Scan(wanted)
    for stmt in body:
        scan.visit(stmt)
    return scan.found


class Branches(OwnStatements):
    def visit_Return(self, node: ast.Return) -> ast.stmt:
        e = node.value
        if not isinstance(e, ast.IfExp) or not any(isinstance(n, ast.expr) and live_parts(n) for n in walk(e)):
            return node
        yes, no = placed(ast.Return(e.body), node), placed(ast.Return(e.orelse), node)
        return self.visit(placed(ast.If(e.test, [yes], [no]), node))


def substituted(value: ast.expr, given: Mapping[str, ast.expr], at: ast.AST) -> ast.expr:
    made = copied(value)
    for n in walk(made):
        placed(n, at)

    class Arguments(Transformer):
        def visit_Name(self, node: ast.Name) -> ast.expr:
            found = given.get(node.id)
            return copied(found) if found is not None and isinstance(node.ctx, ast.Load) else node

    return Arguments().visit(made)


def built_value(func: ast.AST | None) -> ast.expr | None:
    if not isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef) or func.decorator_list:
        return None
    a = func.args
    body = undocumented(func.body)
    if a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or len(body) != 1:
        return None
    only = body[0]
    value = only.value if isinstance(only, ast.Return) else None
    return value if live_parts(value) is not None else None


def given_arguments(call: ast.Call, func: Function) -> dict[str, ast.expr] | None:
    names = [a.arg for a in func.args.args]
    found = bind(call, Parameters(names, required=names))
    return found.given if isinstance(found, Bound) else None


def free_names(value: ast.expr, params: Collection[str]) -> set[str]:
    return read_names(value) - bound_names(value) - set(params)


def inlined_value(e: ast.expr, defs: Mapping[str, ast.AST], shadowed: set[str]) -> ast.expr | None:
    call = e.value if isinstance(e, ast.Await) else e
    func = defs.get(called_name(call) or "")
    value = built_value(func)
    if value is None or not isinstance(call, ast.Call) or not isinstance(func, Function):
        return None
    given = given_arguments(call, func)
    if given is None or isinstance(e, ast.Await) != isinstance(func, ast.AsyncFunctionDef):
        return None
    pure = all(not isinstance(n, IMPURE) for arg in given.values() for n in walk(arg))
    once = all(len(read_as(walk(value), name)) <= 1 for name in given)
    if not pure or not once or free_names(value, given) & shadowed:
        return None
    return substituted(value, given, e)


class Inlining(OwnStatements):
    def __init__(self, defs: Mapping[str, ast.AST], shadowed: set[str]) -> None:
        self.defs = defs
        self.shadowed = shadowed
        self.inlined: set[str] = set()

    def value(self, e: ast.expr) -> ast.expr:
        if isinstance(e, ast.IfExp):
            e.body, e.orelse = self.value(e.body), self.value(e.orelse)
            return e
        made = inlined_value(e, self.defs, self.shadowed)
        if made is None:
            return e
        self.inlined.add(called_name(e.value if isinstance(e, ast.Await) else e) or "")
        return made

    def visit_Return(self, node: ast.Return) -> ast.Return:
        node.value = None if node.value is None else self.value(node.value)
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.Assign:
        node.value = self.value(node.value)
        return node


def stream_assignment(stmt: ast.stmt) -> tuple[str, Live] | None:
    name = assigned_name(stmt) if isinstance(stmt, ast.Assign) else None
    live = live_parts(stmt.value) if isinstance(stmt, ast.Assign) else None
    return None if live is None or name is None else (name, live)


def named_member(node: ast.AST | None) -> str | None:
    return node.attr if isinstance(node, ast.Attribute) else None


def kept_variable(body: list[ast.stmt], name: str) -> list[tuple[ast.Return, bool, bool]] | None:
    parents: dict[ast.AST, ast.AST] = {}
    for stmt in body:
        parents |= parents_in(stmt)
    uses = names_of(body, name)
    stores = [n for n in uses if isinstance(n.ctx, ast.Store)]
    reached = [n for n in uses if isinstance(parents.get(n), ast.Return)]
    plain = [n for n in uses if n not in stores and n not in reached]
    if len(stores) != 1 or not all(named_member(parents.get(n)) in ALLOWED_USES for n in plain):
        return None
    found = returned_streams(body, lambda r: named(r.value, (name,)))
    unguarded = bool(found) and not any(guard for _, guard, _ in found)
    return found if unguarded and len(found) == len(reached) else None


def held_return(node: ast.Return, name: str, source: ast.expr, waits: bool) -> None:
    flag = placed(ast.Constant(int(waits)), node)
    node.value = placed(ast.Call(loaded(HELD, node), [loaded(name, node), copied(source), flag], []), node)


def kept_variables(body: list[ast.stmt]) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in body:
        found = stream_assignment(stmt)
        returns = None if found is None else kept_variable(body, found[0])
        if found is None or returns is None:
            out.append(stmt)
            continue
        name, live = found
        held, source = source_of(live, f"$held_{name}", stmt)
        out += held
        out.append(assigning(name, head_of(live, stmt), stmt))
        for node, _, _ in returns:
            held_return(node, name, source, live.waits)
    return out


def prepared(body: list[ast.stmt], inlining: Inlining) -> list[ast.stmt]:
    return kept_variables(replaced_in(replaced_in(body, inlining), Branches()))
