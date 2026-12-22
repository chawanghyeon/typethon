import ast
from dataclasses import dataclass, field

from typethon.astutil import (
    assigned_target,
    assigning,
    attributes_in,
    called_name,
    falls_through,
    functions_by_name,
    has_yield,
    is_method,
    is_place,
    loaded,
    named,
    own_nodes,
    placed,
    read_names,
    sole_argument,
    store_name,
)
from typethon.web_names import intrinsic_call
from typethon.web_params import Function, Unit

COLLECTED = "$stream_response"
CHUNK = "$chunk"
ASYNC_ITERATORS = ("AsyncIterator", "AsyncGenerator", "AsyncIterable")


def collected(content: ast.expr, rest: list[ast.expr], waits: bool, node: ast.Call) -> ast.Call:
    chunk = store_name(CHUNK, node)
    part = intrinsic_call("encoded", [loaded(CHUNK, node)], node)
    items = placed(ast.ListComp(part, [ast.comprehension(chunk, content, [], int(waits))]), node)
    join = placed(ast.Attribute(placed(ast.Constant(b""), node), "join", ast.Load()), node)
    body = placed(ast.Call(join, [items], []), node)
    return placed(ast.Call(loaded(COLLECTED, node), [body, *rest], []), node)


@dataclass(frozen=True)
class Live:
    content: ast.expr
    rest: list[ast.expr]
    waits: bool


def joined_items(body: ast.expr) -> ast.comprehension | None:
    items = sole_argument(body) if isinstance(body, ast.Call) and is_method(body, "join") else None
    if not isinstance(items, ast.ListComp) or len(items.generators) != 1:
        return None
    gen = items.generators[0]
    return gen if isinstance(gen.target, ast.Name) and gen.target.id == CHUNK else None


def live_parts(value: ast.expr | None) -> Live | None:
    if not isinstance(value, ast.Call) or called_name(value) != COLLECTED or len(value.args) != 4 or value.keywords:
        return None
    gen = joined_items(value.args[0])
    return None if gen is None else Live(gen.iter, value.args[1:], bool(gen.is_async))


class Scan(ast.NodeVisitor):
    def __init__(self) -> None:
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
        if live_parts(node.value) is not None:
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


def waited(e: ast.expr, at: ast.AST) -> ast.stmt:
    return placed(ast.Expr(placed(ast.Await(e), at)), at)


def pouring(live: Live, source: ast.expr, n: int, request: str, at: ast.AST) -> list[ast.stmt]:
    def call(name: str, *more: ast.expr) -> ast.Call:
        return intrinsic_call(name, [loaded(request, at), *more], at)

    send = placed(ast.Expr(call("send", loaded(f"$made{n}", at))), at)
    chunk = store_name(CHUNK, at)
    put = waited(call("stream_put", intrinsic_call("encoded", [loaded(CHUNK, at)], at)), at)
    kind = ast.AsyncFor if live.waits else ast.For
    body = [waited(call("stream_open"), at), placed(kind(chunk, source, [put], []), at), waited(call("stream_end"), at)]
    leave = placed(ast.ExceptHandler(loaded("CancelledError", at), None, [placed(ast.Pass(), at)]), at)
    return [send, placed(ast.Try(body, [leave], [], []), at), placed(ast.Return(None), at)]


def expansion(live: Live, n: int, request: str, wrap: bool, at: ast.AST) -> tuple[list[ast.stmt], list[ast.stmt]]:
    name = f"$source{n}"
    first: list[ast.stmt] = [] if is_place(live.content) else [assigning(name, live.content, live.content)]
    source = live.content if is_place(live.content) else loaded(name, at)
    head = placed(ast.Call(loaded(COLLECTED, at), [placed(ast.Constant(b""), at), *live.rest], []), at)
    first.append(assigning(f"$made{n}", head, at))
    pour = pouring(live, source, n, request, at)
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
    found = (f.get(name) for f in (functions_by_name(ast.walk(f)) for f in reversed(stack)))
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
    for n in ast.walk(stack[-1]) if stack else []:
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
