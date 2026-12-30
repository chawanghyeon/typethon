import ast
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.fastapi.classify import embeds_body, flat_body
from typethon.libraries.fastapi.file_prelude import FILE_PRELUDE
from typethon.libraries.fastapi.generators import GEN, streamed_route, take_lead
from typethon.libraries.fastapi.gzip import GZIP_PRELUDE
from typethon.libraries.fastapi.handlers import HANDLER, Handling, handler_of, socket_handler_of
from typethon.libraries.fastapi.inline import Expansion, bound_names, expanded, typed, yielded_name
from typethon.libraries.fastapi.middleware import (
    CALL,
    call_name,
    installs,
    layer_name,
    socket_verdicts,
    stacked_layers,
    streams_live,
)
from typethon.libraries.fastapi.names import ENTRY, SOLVED, V, made, w
from typethon.libraries.fastapi.params import (
    ANY,
    BODY_KINDS,
    FORM_KINDS,
    Function,
    Unit,
    cache_key,
    is_file,
    is_mutable,
    leaf,
)
from typethon.libraries.fastapi.prelude import (
    BASE_PATH,
    EVENTS_PRELUDE,
    MAKE_REQUEST,
    MIDDLEWARE_PRELUDE,
    PRELUDE,
    REQUEST_INIT,
    REQUEST_STATE,
    SECURITY,
    STREAM_PRELUDE,
    URL_PRELUDE,
)
from typethon.libraries.fastapi.program import WebProgram, awaited, dependency_type, keyword_arguments, running
from typethon.libraries.fastapi.serving import CHECKED_PORT, LATE_PORT, SERVE_SOURCE
from typethon.libraries.fastapi.session import REQUEST_SESSION, SESSION_CLASS, SESSION_PRELUDE, check_session_calls
from typethon.libraries.fastapi.socket_prelude import SOCKET_PRELUDE
from typethon.libraries.fastapi.startup import dependency_call, lifespan_function
from typethon.libraries.fastapi.startup_options import HOLDERS
from typethon.libraries.fastapi.web_model import (
    FORM_LIMIT_KEYS,
    Dependency,
    ParamKind,
    Read,
    RouteParam,
    RouteSpec,
    Streaming,
    WebApp,
    WebServer,
)
from typethon.libraries.json.crossing import ModelField
from typethon.middle.exceptions import Exceptions, ancestors
from typethon.middle.natives import HIDDEN, built
from typethon.middle.types import NONE
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.astutil import anchor_of, placed, tree_text
from typethon.syntax.calls import called_name, calls_within, method_call
from typethon.syntax.contracts import OWN, contract_of, mode_of
from typethon.syntax.expressions import string_literal
from typethon.syntax.imports import keep_names
from typethon.syntax.made_names import made_name
from typethon.syntax.names import IDENTIFIER, loaded_names, plain_names, rebound_name
from typethon.syntax.new_nodes import loaded, with_return
from typethon.syntax.statements import after_imports
from typethon.syntax.substitution import renamed_within
from typethon.syntax.walk import copied, nodes_in, walk
from typethon.validate.class_shape import merged_order

REQUEST = f"{V}request"
RESPONSE = f"{V}sub"
TASKS = f"{V}tasks"
READY = f"{V}ready"
READYING = f"{READY}: WebTasks = WebTasks()\n    {READY}, {TASKS} = {TASKS}, {READY}"
HELD = f"{V}held_tasks"
SOCKET = f"{V}ws"
FAILURE = f"{V}e"
VERDICT = f"{V}verdict"
SWALLOWED = "a dependency with `yield` caught an exception and did not raise it again"
STARTED = "Caught handled exception, but response already started."
UNHANDLED = f'{w("send")}({REQUEST}, {V}made_response(b"Internal Server Error", 500, "text/plain", None))'
OPENED = "Expected ASGI message 'websocket.send' or 'websocket.close', but got 'websocket.http.response.start'."
READ_ORDER = (
    (ParamKind.PATH,),
    (ParamKind.QUERY,),
    (ParamKind.HEADER,),
    (ParamKind.COOKIE,),
    BODY_KINDS,
)
READ_KINDS = tuple(kind for kinds in READ_ORDER for kind in kinds)
SPELLING = ("typing", "typing_extensions", "collections.abc", "contextlib")
IMPORTS = "import asyncio\nfrom typing import Self\nfrom typethon import borrow, inout, own\n"
GENERATOR_IMPORTS = "from collections.abc import AsyncIterator, Iterator\n"
BUILTIN_DEPTH = {"Exception": 0, "HTTPException": 1, "RequestValidationError": 2}
HTTP_ERRORS = ("HTTPException", "StarletteHTTPException")
LAYERED_APP = (
    "async def {inner}({request}: inout[WebRequest]) -> None:\n"
    "    {n}: int = {match}({request})\n"
    "{guarded}\n"
    "async def {call}({request}: inout[WebRequest]) -> WebResponse:\n"
    "    await {inner}({request})\n"
    "    return {taken}({request})\n"
    "async def {app}({request}: inout[WebRequest], {n}: int) -> None:\n"
    "    try:\n"
    "        {made} = await {layer}({request})\n"
    "        {send}({request}, {made})\n"
)
SOCKET_ENTRY = f"{V}socket_entry"
MIDDLEWARE_NEEDS = {"SessionMiddleware": "session", "GZipMiddleware": "gzip"}
LATE_FUNCTIONS = {"host": ("late_host", "str"), "port": ("given_port", "int")}
LIVE = "live"
DELIVERS = "delivers"


@dataclass
class Enter:
    dep: Dependency
    ok: str | None
    var: str
    scope: str
    values: dict[str, str]
    early: bool


Step = str | Enter


def annotation_text(p: RouteParam) -> str:
    node = p.info.node
    assert isinstance(node, ast.arg) and node.annotation is not None
    return tree_text(contract_of(node.annotation)[1])


def can_fail(params: list[RouteParam]) -> bool:
    return any(p.kind in READ_KINDS or (p.depends is not None and can_fail(running(p.depends).params)) for p in params)


def kinds_of(params: list[RouteParam]) -> set[ParamKind]:
    below = [q for p in params if p.depends is not None for q in kinds_of(running(p.depends).params)]
    return {p.kind for p in params} | set(below)


def rebound(body: list[ast.stmt]) -> set[str]:
    nodes = nodes_in(body)
    return {n.id for n in nodes if rebound_name(n)}.union(n.arg for n in nodes if isinstance(n, ast.arg))


def background_calls(func: Function) -> list[ast.Call]:
    return [call for call in calls_within(func) if called_name(call) == "$background"]


class RouteWriter:
    def __init__(self, program: WebProgram, spec: RouteSpec, index: int) -> None:
        self.program = program
        self.spec = spec
        self.route = spec.route
        self.index = index
        self.steps: list[Step] = []
        self.count = 0
        self.cached: dict[str, str] = {}
        self.files: dict[str, str] = {}
        self.embed = self.form = False
        self.generated: list[ast.stmt] = []
        self.same: dict[str, str] = {}
        self.kinds: set[ParamKind] = set()
        self.scoped = self.holds = self.late = False

    def put(self, text: str) -> None:
        self.steps.append(text)

    def name(self, prefix: str) -> str:
        self.count += 1
        return f"{V}{prefix}{self.count}"

    def function(self) -> list[ast.stmt]:
        flat = flat_body(self.route.params, self.route.dependencies)
        self.spec.reads = bool(flat)
        self.embed = embeds_body(flat, self.program.unit)
        self.form = bool(flat) and self.body_kind(flat) == "form"
        params = [*self.route_dependencies(), *self.route.params]
        if self.route.websocket:
            self.put(f"{SOCKET}: WebSocket = WebSocket(ttw__handle={w('ws_open')}({REQUEST}))")
        self.kinds = kinds_of(params)
        if ParamKind.RESPONSE in self.kinds:
            self.put(f"{RESPONSE}: WebResponse = WebResponse(b'', None, None)")
        if ParamKind.BACKGROUND in self.kinds:
            self.refuse_response_tasks()
            self.put(f"{TASKS}: WebTasks = WebTasks()")
        if self.limited():
            self.put(self.limits_text(self.spec.reads))
        if flat:
            unread = f"raise HTTPException({w('refusal')}({REQUEST}), {w('refused')}({REQUEST}), None, True)"
            self.put(f"if not {w('body')}({REQUEST}, {self.body_mode(flat)}):\n    {unread}")
            self.put(f"if {w('count')}({REQUEST}) > 0:\n    {self.failure(False)}\n    return")
        values = self.solve(params)
        self.same = self.repeated(values)
        self.ends()
        handler = self.handler()
        self.finish(params, values, isinstance(handler, ast.AsyncFunctionDef))
        head = f"async def {V}route{self.index}({REQUEST}: inout[WebRequest]) -> None: pass"
        [func] = built(head, self.route.node)
        assert isinstance(func, ast.AsyncFunctionDef)
        func.body = self.body(self.steps, False)
        return [*self.generated, handler, func]

    @property
    def live(self) -> bool:
        program, app = self.program, self.program.apps[self.spec.app]
        layered = streams_live(program.app, program.unit, program.server.request_state)
        return layered and (app is program.app or not app.middleware)

    def ends(self) -> None:
        if self.route.websocket:
            return
        entered = [step for step in self.steps if isinstance(step, Enter)]
        given = bool(self.response_tasks())
        after = given or ParamKind.BACKGROUND in self.kinds or not all(step.early for step in entered)
        self.late = self.live and after
        self.scoped = bool(entered) or self.late
        self.holds = given and self.scoped
        if self.holds:
            self.steps.insert(0, f"{HELD}: list[WebTasks] = []")
        if self.late:
            note_delivery(self.program)

    def repeated(self, values: dict[str, str]) -> dict[str, str]:
        first: dict[str, str] = {}
        same: dict[str, str] = {}
        for p in self.route.params:
            if p.kind is ParamKind.DEPENDS and is_mutable(p.info.type) and values[p.name] != "None":
                kept = first.setdefault(values[p.name], p.name)
                same |= {p.name: kept} if kept != p.name else {}
        return same

    def merged(self, node: Function) -> Function:
        if not self.same:
            return node
        node = copied(node)
        for p in self.route.params:
            if p.name in self.same and rebound(node.body) & {p.name, self.same[p.name]}:
                raise error_at(
                    p.info.node,
                    Code.INVALID_ARGUMENTS,
                    f"`{p.name}` and `{self.same[p.name]}` are one object, and `{node.name}` gives one of the names "
                    "another value",
                    help_only(f"take the dependency once, as `{self.same[p.name]}`"),
                )
        given = [a for a in fixed_parameters(node.args) if a.arg not in self.same]
        node.args = ast.arguments([], [], None, given, [None] * len(given), None, [])
        node.body = renamed_within(node.body, self.same)
        return node

    def limited(self) -> bool:
        return not self.route.websocket and (self.route.max_body is not None or bool(self.route.form_limits))

    def limits_text(self, reads: bool) -> str:
        given = dict(self.route.form_limits)
        sizes = [self.route.max_body, *(given.get(k) for k in FORM_LIMIT_KEYS)]
        shown = ", ".join(str(-1 if size is None else size) for size in sizes)
        return f"if not {w('limits')}({REQUEST}, {shown}, {reads}):\n    return"

    def response_tasks(self) -> list[ast.Call]:
        return background_calls(self.program.unit_function(self.route.func))

    def refuse_response_tasks(self) -> None:
        given = self.response_tasks()
        if given:
            raise error_at(
                given[0],
                Code.INVALID_ARGUMENTS,
                "FastAPI runs the `background` of a returned response and drops the `BackgroundTasks` of its request",
                help_only("give every task to the response, or return the response without `background`"),
            )

    def handler(self) -> Function:
        program = self.program
        node = self.merged(program.unit_function(self.route.func))
        if self.route.websocket:
            return socket_handler_of(node, self.spec, self.index)
        if self.spec.stream is not None:
            node = self.streamed(node, self.spec.stream)
        handling = Handling(program.unit.models, self.live, program.unit.defs)
        handling.typed = self.untyped_dependencies()
        made = handler_of(node, self.spec, self.index, handling)
        if handling.streams:
            note_delivery(program)
        program.inlined |= handling.inlined
        if self.holds:
            self.hold(made)
        if self.leads:
            take_lead(made)
        return made

    @property
    def leads(self) -> bool:
        return self.spec.stream is not None and ParamKind.RESPONSE in self.kinds

    def hold(self, made: Function) -> None:
        [shape] = built(f"def {V}shape({HELD}: inout[list[WebTasks]]) -> None: pass", made)
        assert isinstance(shape, ast.FunctionDef)
        made.args.args += shape.args.args
        for call in background_calls(made):
            call.func = loaded(made_name(f"{V}held"), call.func)
            call.args.append(loaded(made_name(HELD), call))

    def untyped_dependencies(self) -> dict[str, str]:
        found = {
            p.name: dependency_type(p.depends, self.program.unit)
            for p in self.route.params
            if p.kind is ParamKind.DEPENDS and p.depends is not None and p.info.type == ANY
        }
        return {name: text for name, text in found.items() if text not in ("", "None")}

    def streamed(self, node: Function, stream: Streaming) -> Function:
        server = self.program.server
        gen, node = streamed_route(node, self.spec, self.index, server.ping_ms)
        self.generated.append(gen)
        self.program.needs |= {"stream", "generators", *(["events"] if stream.kind == "sse" else [])}
        return node

    def body(self, steps: list[Step], ended: bool) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for i, step in enumerate(steps):
            if isinstance(step, Enter):
                out += self.entered(step, steps[i + 1 :], ended or step.early)
                return out if ended or not step.early else [*out, *self.delivered(True)]
            out += built(step, self.route.node)
        return out if ended else [*out, *self.delivered(False)]

    def delivered(self, checked: bool) -> list[ast.stmt]:
        if not self.scoped:
            return []
        lines = [f"if not {w('answered')}({REQUEST}):\n    raise RuntimeError({SWALLOWED!r})"] if checked else []
        if self.late:
            lines.append(delivery(self.program))
        lines += self.task_lines()
        return [stmt for line in lines for stmt in built(line, self.route.node)]

    def task_lines(self) -> list[str]:
        lines = []
        for used, test, tasks in (
            (ParamKind.BACKGROUND in self.kinds, f"len({TASKS}.order) > 0", READY if self.adds_late() else TASKS),
            (self.holds, f"len({HELD}) > 0", f"{HELD}.pop()"),
        ):
            run = f"{V}run_tasks({tasks})"
            started = f"await {run}" if self.late else f"asyncio.create_task({run})"
            taken = f"\n    {READYING}" if tasks == READY else ""
            lines += [f"if {test}:{taken}\n    {started}"] if used else []
        return lines

    def adds_late(self) -> bool:
        entered = [step.dep for step in self.steps if isinstance(step, Enter)]
        return any(p.kind is ParamKind.BACKGROUND for dep in entered for p in dep.params)

    def entered(self, step: Enter, rest: list[Step], ended: bool) -> list[ast.stmt]:
        node = self.program.unit_function(step.dep.func)
        returns = dependency_type(step.dep, self.program.unit)
        entry = Expansion(step.scope, step.values, step.var, returns, self.name("c"))
        inside = expanded(node, entry, lambda: self.body(rest, ended))
        if step.ok is None:
            return inside
        [test] = built(f"if {step.ok}: pass", self.route.node)
        assert isinstance(test, ast.If)
        test.body = inside
        var = yielded_name(node, step.scope, step.values) or step.var
        known = returns == "None" or var in step.values.values()
        unset = [] if known else built(self.unset_text(var, returns, step.dep), self.route.node)
        test.orelse = [*unset, *self.body(rest, ended)]
        return [test]

    def unset_text(self, var: str, returns: str, dep: Dependency) -> str:
        if returns:
            return f"{var}: {returns} = {w('unset')}()"
        return f"{var} = {w('unset')}({dep.func!r})"

    def body_mode(self, flat: list[RouteParam]) -> int:
        if self.body_kind(flat) == "form":
            return 1
        return 0 if self.route.strict_content else 2

    def body_kind(self, flat: list[RouteParam]) -> str:
        forms = [p for p in flat if p.kind in FORM_KINDS]
        if forms and len(forms) != len(flat):
            raise error_at(
                flat[0].info.node, Code.INVALID_ARGUMENTS, "a route reads its body as a form or as JSON, not both"
            )
        return "form" if forms else "json"

    def route_dependencies(self) -> list[RouteParam]:
        found = []
        for i, dep in enumerate(self.route.dependencies):
            info = ModelField(f"dependency {i}", NONE, self.route.node)
            found.append(RouteParam(info.name, ParamKind.DEPENDS, info, depends=dep))
        return found

    def solve(self, params: list[RouteParam]) -> dict[str, str]:
        values: dict[str, str] = {}
        for p in params:
            if p.kind is ParamKind.DEPENDS:
                values[p.name] = self.dependency(p)
        for kinds in READ_ORDER:
            for p in params:
                if p.kind in kinds:
                    values[p.name] = self.read(p)
        for p in params:
            if p.kind is ParamKind.SCOPES:
                values[p.name] = self.scopes(p)
        given = {
            ParamKind.REQUEST: REQUEST,
            ParamKind.RESPONSE: RESPONSE,
            ParamKind.BACKGROUND: TASKS,
            ParamKind.WEBSOCKET: SOCKET,
        }
        return values | {p.name: given[p.kind] for p in params if p.kind in given}

    def scopes(self, p: RouteParam) -> str:
        var = self.name("v")
        self.put(f"{var}: SecurityScopes = SecurityScopes({' '.join(p.scopes)!r})")
        return var

    def read(self, p: RouteParam) -> str:
        var, k = self.name("v"), len(self.program.server.reads)
        self.program.server.reads.append(Read(p, self.embed))
        value = f"{w('read')}({REQUEST}, {k})"
        if p.info.default is not None:
            value = f"{value} if {w('given')}({REQUEST}, {k}) else {tree_text(p.info.default)}"
        stored = f"{var}: {annotation_text(p)} = {value}"
        if is_file(p.info.type):
            return self.read_file(p, var, stored)
        self.put(stored)
        return var

    def read_file(self, p: RouteParam, var: str, stored: str) -> str:
        node = p.info.node
        assert isinstance(node, ast.arg) and node.annotation is not None
        kept = mode_of(node.annotation) == OWN
        key = f"{p.info.key} {annotation_text(p)} {p.info.constraints}"
        held = self.files.get(key)
        if held is not None:
            self.put(f"if {w('count')}({REQUEST}) > 0:\n    {stored}")
            return f"{HIDDEN}copy({held})" if kept else held
        self.put(stored)
        if not kept:
            self.files[key] = var
        return var

    def dependency(self, p: RouteParam) -> str:
        dep = p.depends
        assert dep is not None
        if dep.lifespan:
            return self.program.life_value(dep)
        used = running(dep)
        ok = self.name("ok") if can_fail(used.params) else None
        before = self.name("n")
        if ok is not None:
            self.put(f"{before}: int = {w('count')}({REQUEST})")
        values = self.solve(used.params)
        if used.yields:
            self.files = {key: var for key, var in self.files.items() if var not in values.values()}
        if ok is not None:
            self.put(f"{ok}: bool = {w('count')}({REQUEST}) == {before}")
        key = cache_key(dep)
        if dep.use_cache and key in self.cached:
            return self.cached[key]
        var = self.enter(p, used, ok, values)
        self.cached.setdefault(key, var)
        return var

    def enter(self, p: RouteParam, dep: Dependency, ok: str | None, values: dict[str, str]) -> str:
        returns, var = dependency_type(dep, self.program.unit), self.name(SOLVED)
        if dep.yields:
            scope = self.name("d")
            self.steps.append(Enter(dep, ok, var, scope, values, self.ends_early(p)))
            return yielded_name(self.program.unit_function(dep.func), scope, values) or var
        call = dependency_call(dep, values)
        if returns == "None":
            self.put(f"if {ok}:\n    {call}" if ok else call)
            return "None"
        self.put(f"{var}{typed(returns)} = {call} if {ok} else {w('unset')}()" if ok else f"{var} = {call}")
        return var

    def ends_early(self, p: RouteParam) -> bool:
        assert p.depends is not None
        early = p.depends.scope == "function"
        before = next((s for s in self.steps if isinstance(s, Enter) and s.early), None)
        if early or before is None:
            return early
        raise error_at(
            p.info.node,
            Code.INVALID_ARGUMENTS,
            f'`{before.dep.func}` with `scope="function"` ends before the answer is sent, and `{p.depends.func}`, '
            "which starts after it, ends after the answer is sent",
            help_only(f"put `{p.depends.func}` before `{before.dep.func}`, or give both the same scope"),
        )

    def failure(self, raises: bool) -> str:
        if self.route.websocket:
            return f"raise WebSocketRequestValidationError(ttw__errors_json={w('errors')}({REQUEST}))"
        if raises or "RequestValidationError" in self.program.apps[self.spec.app].handlers:
            return (
                f"raise RequestValidationError(ttw__errors_json={w('errors')}({REQUEST}), "
                f"ttw__body_json={w('body_json')}({REQUEST}, {self.form}))"
            )
        return f"{w('invalid')}({REQUEST})"

    def handler_values(self, values: dict[str, str]) -> dict[str, str]:
        seen: set[str] = set()
        out: dict[str, str] = {}
        for p in self.route.params:
            if p.name in self.same:
                continue
            value = values[p.name]
            repeated = value in seen and is_mutable(p.info.type)
            seen.add(value)
            out[p.name] = f"{HIDDEN}copy({value})" if repeated else value
        return out

    def after_call(self) -> list[str]:
        lines = []
        if ParamKind.RESPONSE in self.kinds:
            lines.append(f"{w('merge')}({REQUEST}, {RESPONSE}, {self.index - 1})")
        return lines if self.scoped else [*lines, *self.task_lines()]

    def finish(self, params: list[RouteParam], values: dict[str, str], streams: bool) -> None:
        passed = [p for p in self.route.params if p.name not in {*self.same, self.route.request}]
        given = keyword_arguments(passed, self.handler_values(values))
        kept = [HELD] if self.holds else [f"{HIDDEN}copy({RESPONSE})"] if self.leads else []
        lead = "" if self.route.websocket else ", ".join([REQUEST, *kept])
        lead += ", " if lead and given else ""
        call = awaited(f"{V}handler{self.index}({lead}{given})", self.route.is_async or streams)
        lines = [call, *([] if self.route.websocket else self.after_call())]
        if can_fail(params):
            failed = self.failure(self.scoped)
            rest = "".join(f"\n    {line}" for text in lines for line in text.split("\n"))
            self.put(f"if {w('count')}({REQUEST}) > 0:\n    {failed}\nelse:{rest}")
        else:
            self.put("\n".join(lines))


def note_delivery(program: WebProgram) -> None:
    program.needs |= {DELIVERS, *([LIVE] if program.app.middleware else [])}


def delivery(program: WebProgram) -> str:
    return f"await {w('settled')}({REQUEST})" if program.app.middleware else f"{w('deliver')}({REQUEST})"


def has_sockets(program: WebProgram) -> bool:
    return any(spec.route.websocket for spec in program.specs)


def numbered(numbers: list[int], depth: str) -> list[str]:
    lines: list[str] = []
    for number in numbers:
        lines += [
            f"{depth}{'elif' if lines else 'if'} {V}n == {number}:",
            f"{depth}    await {V}route{number}({REQUEST})",
        ]
    return lines


def route_lines(program: WebProgram, app: WebApp, depth: str) -> list[str]:
    n = f"{V}n"
    numbers = [app.first + 1 + i for i, r in enumerate(app.routes) if not r.websocket]
    if custom(app) and numbers:
        handlers, _ = exception_handlers(program, app)
        lines = [f"{depth}try:", *numbered(numbers, f"{depth}    "), *caught_lines(program, handlers, depth)]
    else:
        lines = numbered(numbers, depth)
    return [*lines, f"{depth}if {n} < 0:", f"{depth}    raise {V}refused({REQUEST}, {n})"]


def dispatch_source(program: WebProgram) -> str:
    n = f"{V}n"
    lines = [f"async def {V}dispatch({REQUEST}: inout[WebRequest]) -> None:", f"    {n}: int = {w('match')}({REQUEST})"]
    for app in program.apps[1:]:
        lines += [
            f"    if {w('scope')}({REQUEST}) == {app.index}:",
            f"        await {V}app{app.index}({REQUEST}, {n})",
            "        return",
        ]
    return "\n".join([*lines, *route_lines(program, program.app, "    ")]) + "\n"


def depth(name: str, unit: Unit, seen: tuple[str, ...] = ()) -> int:
    node = unit.defs.get(name)
    if isinstance(node, ast.ClassDef) and node.bases and name not in seen:
        return 1 + max(depth(leaf(base) or "Exception", unit, (*seen, name)) for base in node.bases)
    known = Exceptions({}, unit.libraries.exceptions)
    return BUILTIN_DEPTH.get(name, len(ancestors(name, known)) - 2 if name in known.known else 1)


def lookup_order(name: str, unit: Unit, seen: tuple[str, ...] = ()) -> list[str]:
    node = unit.defs.get(name)
    if not isinstance(node, ast.ClassDef) or name in seen:
        return ancestors(name, Exceptions({}, unit.libraries.exceptions))
    above = [lookup_order(leaf(base) or "Exception", unit, (*seen, name)) for base in node.bases]
    return [name, *(merged_order([*above, [line[0] for line in above]]) or [])]


def shared_handlers(found: dict[str, str], unit: Unit) -> dict[str, str]:
    joined = [n.name for n in unit.defs.values() if isinstance(n, ast.ClassDef) and len(n.bases) > 1]
    orders = {name: lookup_order(name, unit) for name in joined if name not in found}
    wanted = {name: [above for above in order if above in found] for name, order in orders.items()}
    return {name: found[above[0]] for name, above in wanted.items() if len(above) > 1 and "Exception" in orders[name]}


def handler_answer(program: WebProgram, function: str) -> str:
    node = program.unit.defs[function]
    return awaited(f"{function}({REQUEST}, {FAILURE})", isinstance(node, ast.AsyncFunctionDef))


def handler_call(program: WebProgram, function: str) -> str:
    return f"{w('send')}({REQUEST}, {handler_answer(program, function)})"


def handler_expressions(program: WebProgram, app: WebApp) -> dict[str, str]:
    found = {
        "StarletteHTTPException": f"{V}http_answer({REQUEST}, {FAILURE})",
        "RequestValidationError": f"{w('invalid')}({REQUEST})",
        "Exception": f"{w('server_error')}({REQUEST}, {FAILURE})",
    }
    for name, function in app.handlers.items():
        found[name] = handler_call(program, function)
    found.setdefault("HTTPException", found["StarletteHTTPException"])
    return found


def custom(app: WebApp) -> bool:
    return bool(app.statuses) or any(name != "Exception" for name in app.handlers)


def picks_handler(app: WebApp) -> bool:
    return bool(app.statuses) or "HTTPException" in app.handlers


def exception_handlers(program: WebProgram, app: WebApp) -> tuple[list[tuple[str, str]], str]:
    found = handler_expressions(program, app)
    outer = found.pop("Exception")
    del found["StarletteHTTPException"]
    if picks_handler(app):
        found["HTTPException"] = f"await {V}status{app.index}({REQUEST}, {FAILURE})"
    found |= shared_handlers(found, program.unit)
    return sorted(found.items(), key=lambda item: -depth(item[0], program.unit)), outer


def is_http_error(name: str, unit: Unit, seen: tuple[str, ...] = ()) -> bool:
    node = unit.defs.get(name)
    if not isinstance(node, ast.ClassDef) or name in seen:
        return False
    parents = [leaf(base) for base in node.bases]
    return any(p in HTTP_ERRORS or (p is not None and is_http_error(p, unit, (*seen, name))) for p in parents)


def status_source(program: WebProgram, app: WebApp) -> str:
    for name in app.handlers if app.statuses else ():
        if is_http_error(name, program.unit):
            raise error_at(
                program.unit.defs[name],
                Code.INVALID_ARGUMENTS,
                f"`{name}` is a kind of `HTTPException`, and a handler for a status code runs before its handler",
                help_only("give one handler for the status codes and the class, or none for the class"),
            )
    lines = [f"async def {V}status{app.index}({REQUEST}: inout[WebRequest], {FAILURE}: HTTPException) -> None:"]
    found = handler_expressions(program, app)
    chosen = [(f"{FAILURE}.status_code == {code}", handler_call(program, name)) for code, name in app.statuses.items()]
    chosen.append((f"{FAILURE}.ttw__starlette", found["StarletteHTTPException"]))
    for i, (test, expression) in enumerate(chosen):
        lines += [f"    {'elif' if i else 'if'} {test}:", f"        {expression}"]
    lines += ["    else:", f"        {found['HTTPException']}"]
    return "\n".join(lines) + "\n"


def verdict_lines(verdicts: list[str], depth: str) -> list[str]:
    lines: list[str] = []
    for verdict in verdicts:
        target = f"{V}host_target({REQUEST}, {VERDICT})"
        lines += [f"{depth}{VERDICT} = {verdict}", f"{depth}if {VERDICT} != 0:"]
        lines += [f"{depth}    {w('ws_refuse')}({REQUEST}, {target})", f"{depth}    return"]
    return lines


def socket_numbers(app: WebApp) -> list[int]:
    return [app.first + 1 + i for i, r in enumerate(app.routes) if r.websocket]


def socket_answers(program: WebProgram, app: WebApp, depth: str) -> list[str]:
    lines: list[str] = []
    for name, expression in exception_handlers(program, app)[0]:
        lines += [f"{depth}except {name} as {FAILURE}:", f"{depth}    {expression}"]
        lines += [f"{depth}    if not {w('ws_reply')}({REQUEST}):", f"{depth}        raise RuntimeError({OPENED!r})"]
    return lines


def socket_routes(program: WebProgram, depth: str) -> list[str]:
    lines = numbered(socket_numbers(program.app), depth)
    for app in program.apps[1:]:
        if run := numbered(socket_numbers(app), f"{depth}    "):
            lines += [f"{depth}try:", *run, *socket_answers(program, app, depth)]
    return lines


def socket_entry_source(program: WebProgram, verdicts: dict[int, list[str]]) -> str:
    lines = verdict_lines(verdicts.get(0, []), "        ")
    lines += [f"        {V}n: int = {w('match')}({REQUEST})"]
    for index in (i for i, found in verdicts.items() if i > 0 and found):
        lines += [f"        if {w('scope')}({REQUEST}) == {index}:"]
        lines += verdict_lines(verdicts[index], "            ")
    lines += [f"        if {V}n == 0:", f"            {w('ws_abort')}({REQUEST}, 1000, '')"]
    lines += socket_routes(program, "        ")
    if has_sockets(program):
        nested = [*lines, *socket_failures(), *socket_answers(program, program.app, "    ")]
        lines = ["        try:", *(f"    {line}" for line in nested)]
    head = f"async def {SOCKET_ENTRY}({REQUEST}: inout[WebRequest]) -> None:"
    lines = [head, "    try:", *lines, f"    except Exception as {FAILURE}:"]
    lines += [f"        {w('ws_fail')}({REQUEST}, {FAILURE})"]
    return "\n".join(lines) + "\n"


def socket_failures() -> list[str]:
    return [
        f"    except WebSocketRequestValidationError as {FAILURE}:",
        f"        {w('ws_abort')}({REQUEST}, 1008, '')",
        f"    except WebSocketException as {FAILURE}:",
        f"        {w('ws_abort')}({REQUEST}, {FAILURE}.code, {FAILURE}.reason)",
    ]


def app_source(program: WebProgram, app: WebApp) -> str:
    head = f"async def {V}app{app.index}({REQUEST}: inout[WebRequest], {V}n: int) -> None:"
    return "\n".join([head, *answered_lines(program, app, route_lines(program, app, "        "))]) + "\n"


def caught_lines(program: WebProgram, handlers: list[tuple[str, str]], depth: str) -> list[str]:
    lines: list[str] = []
    again = f"{depth}        raise RuntimeError({STARTED!r}) from {FAILURE}"
    sent = [f"{depth}    if {w('sent')}({REQUEST}):", again] if DELIVERS in program.needs else []
    for name, expression in handlers:
        lines += [f"{depth}except {name} as {FAILURE}:", *sent, f"{depth}    {expression}"]
    return lines


def raised_late(program: WebProgram, app: WebApp) -> list[str]:
    if DELIVERS not in program.needs:
        return []
    function = app.handlers.get("Exception")
    told = [] if function is None else [f"            {handler_answer(program, function)}"]
    return [f"        if {w('sent')}({REQUEST}):", *told, "            raise"]


def failed_lines(program: WebProgram, app: WebApp, outer: str) -> list[str]:
    lines = [f"    except Exception as {FAILURE}:", *raised_late(program, app)]
    if app is program.app or not streams_live(program.app, program.unit, program.server.request_state):
        return [*lines, f"        {outer}"]
    note_delivery(program)
    answer = outer if "Exception" in app.handlers else UNHANDLED
    return [*lines, f"        {answer}", f"        {delivery(program)}", "        raise"]


def guarded_lines(program: WebProgram, run: list[str], handlers: list[tuple[str, str]]) -> list[str]:
    check = [f"        if not {w('answered')}({REQUEST}):", f"            raise RuntimeError({SWALLOWED!r})"]
    return ["    try:", *run, *check, *caught_lines(program, handlers, "    ")]


def answered_lines(program: WebProgram, app: WebApp, run: list[str]) -> list[str]:
    handlers, outer = exception_handlers(program, app)
    return [
        "    try:",
        *(f"    {line}" for line in guarded_lines(program, run, handlers)),
        *failed_lines(program, app, outer),
    ]


def mounted_source(program: WebProgram, app: WebApp, firsts: dict[int, int]) -> str:
    if app.index in firsts:
        return layered_app_source(program, app, firsts[app.index])
    return app_source(program, app)


def layered_app_source(program: WebProgram, app: WebApp, first: int) -> str:
    handlers, outer = exception_handlers(program, app)
    text = LAYERED_APP.format(
        guarded="\n".join(guarded_lines(program, route_lines(program, app, "        "), handlers)),
        request=REQUEST,
        n=f"{V}n",
        made=f"{V}made",
        match=w("match"),
        send=w("send"),
        taken=f"{V}taken",
        inner=f"{V}a{app.index}inner",
        call=call_name(app.index),
        app=f"{V}app{app.index}",
        layer=layer_name(first),
    )
    return text + "\n".join(failed_lines(program, app, outer)) + "\n"


def inner_lines(program: WebProgram, run: list[str], handlers: list[tuple[str, str]]) -> list[str]:
    lines = guarded_lines(program, run, handlers)
    if LIVE not in program.needs or "Exception" not in program.app.handlers:
        return lines
    end = [*raised_late(program, program.app), "        raise"]
    return ["    try:", *(f"    {line}" for line in lines), f"    except Exception as {FAILURE}:", *end]


def called_inner(program: WebProgram) -> list[str]:
    if LIVE not in program.needs:
        return [f"    await {V}inner({REQUEST})"]
    return [
        f"    await {w('run_inner')}({REQUEST})",
        f"    if not {w('ran')}({REQUEST}):",
        f"        await {V}inner({REQUEST})",
    ]


def entry_source(program: WebProgram) -> str:
    run = [f"        await {V}dispatch({REQUEST})"]
    head = f"async def {V}{ENTRY}({REQUEST}: inout[WebRequest]) -> None:"
    head += f"\n    if {w('ws_is')}({REQUEST}):\n        await {SOCKET_ENTRY}({REQUEST})\n        return"
    if not program.app.middleware:
        return "\n".join([head, *answered_lines(program, program.app, run)]) + "\n"
    handlers, outer = exception_handlers(program, program.app)
    lines = [f"async def {V}inner({REQUEST}: inout[WebRequest]) -> None:", *inner_lines(program, run, handlers)]
    lines += [f"async def {CALL}({REQUEST}: inout[WebRequest]) -> WebResponse:", *called_inner(program)]
    lines += [f"    return {V}taken({REQUEST})", head, "    try:"]
    lines += [f"        {V}made = await {V}layer0({REQUEST})", f"        {w('send')}({REQUEST}, {V}made)"]
    return "\n".join([*lines, *failed_lines(program, program.app, outer)]) + "\n"


def read_around(node: ast.AST) -> set[str]:
    if isinstance(node, ast.ClassDef):
        return set[str]().union(*map(read_around, [*node.decorator_list, *node.bases, *node.body]))
    return loaded_names(node) - ({node.name, *bound_names(node)} if isinstance(node, Function) else set())


def referenced(body: list[ast.stmt]) -> set[str]:
    return set[str]().union(*map(read_around, body))


def replaced_functions(program: WebProgram) -> set[str]:
    found: set[str] = set()

    def visit(dep: Dependency) -> None:
        found.update([dep.func] if dep.yields else [])
        for p in dep.params:
            if p.depends is not None:
                visit(p.depends)
        if dep.override is not None:
            visit(dep.override)

    found.update([program.app.lifespan] if program.app.lifespan is not None else [])
    for route in (r for app in program.apps for r in app.routes):
        found.add(route.func)
        for dep in [*route.dependencies, *(p.depends for p in route.params if p.depends is not None)]:
            visit(dep)
    return found


def kept_statements(program: WebProgram, layered: set[str]) -> list[ast.stmt]:
    dropped, count = {*replaced_functions(program), *layered, *program.inlined}, -1
    kept = program.body
    while len(dropped) != count:
        count = len(dropped)
        kept = program.without(dropped)
        dropped -= referenced(kept)
    return kept


def used_words(body: list[ast.stmt]) -> set[str]:
    nodes = [n for s in body if not isinstance(s, ast.ImportFrom) for n in walk(s)]
    texts = [string_literal(n) for n in nodes if isinstance(n, ast.expr)]
    return set(plain_names(nodes)) | {word for text in texts if text for word in IDENTIFIER.findall(text)}


def without_unused(body: list[ast.stmt], generated: list[ast.stmt]) -> list[ast.stmt]:
    used = used_words([*body, *generated])
    kept: list[ast.stmt] = []
    for node in body:
        if isinstance(node, ast.ImportFrom) and node.module in SPELLING:
            if not keep_names(node, used):
                continue
        kept.append(node)
    return kept


def prelude_text(program: WebProgram) -> str:
    text = PRELUDE
    root = program.app.root_path
    if root:
        text = text.replace(BASE_PATH, f'ttw__native_web_part(self, 3), {root + "/"!r}, "")')
    session = "session" in program.needs
    if program.request_fields or session:
        kept = (REQUEST_STATE if program.request_fields else "") + (REQUEST_SESSION if session else "")
        classes = program.request_fields + (SESSION_CLASS if session else "")
        text = classes + text.replace(REQUEST_INIT, REQUEST_INIT + kept) + MAKE_REQUEST
    generators = GENERATOR_IMPORTS if "generators" in program.needs else ""
    return IMPORTS + generators + text + (SECURITY if program.unit.schemes else "") + optional_prelude(program)


def optional_prelude(program: WebProgram) -> str:
    parts = [MIDDLEWARE_PRELUDE] if any(app.middleware for app in program.apps) else []
    parts += [SOCKET_PRELUDE] if has_sockets(program) else []
    parts += [STREAM_PRELUDE] if "stream" in program.needs else []
    parts += [EVENTS_PRELUDE] if "events" in program.needs else []
    parts += [FILE_PRELUDE] if "files" in program.needs else []
    parts += [SESSION_PRELUDE] if "session" in program.needs else []
    parts += [GZIP_PRELUDE] if "gzip" in program.needs else []
    parts += [URL_PRELUDE] if "urls" in program.needs else []
    parts += [CHECKED_PORT, SERVE_SOURCE] if program.server.commanded else []
    parts += [source for holder, source in HOLDERS.items() if holder in program.needs]
    return "".join(parts)


def noted_middleware(program: WebProgram) -> None:
    for kind, need in MIDDLEWARE_NEEDS.items():
        if any(installs(app, program.unit, kind) for app in program.apps):
            program.needs.add(need)
    if "session" in program.needs:
        program.server.request_state = True
        check_session_calls(program.body)


def reads_body(node: ast.AST) -> bool:
    found = method_call(node.value) if isinstance(node, ast.Await) else None
    if found is not None:
        return found[1].attr in ("body", "json")
    return isinstance(node, ast.Name) and node.id == made("request_json")


def raw_bodies(program: WebProgram) -> bool:
    if not any(app.middleware or app.handlers or app.statuses for app in program.apps):
        return False
    return any(map(reads_body, nodes_in(program.without(program.route_functions))))


def worked_out(name: str, returns: str, value: ast.expr, anchor: ast.stmt) -> ast.stmt:
    [made] = built(f"def {V}{name}() -> {returns}:\n    return None\n", anchor)
    function = with_return(made, copied(value))
    placed(function.body[0], value)
    return function


def runtime_functions(app: WebApp, anchor: ast.stmt) -> list[ast.stmt]:
    return [worked_out(f"text_{app.index}_{key}", "str", value, anchor) for key, value in app.runtime.items()]


def late_functions(server: WebServer, anchor: ast.stmt, errors: Diagnostics) -> list[ast.stmt]:
    found: list[ast.stmt] = []
    for key, value in server.late.items():
        name, returns = LATE_FUNCTIONS[key]
        errors.shown[made_name(f"{V}{name}")] = key
        found.append(worked_out(name, returns, value, anchor))
        found += built(CHECKED_PORT + LATE_PORT, anchor) if key == "port" else []
    return found


def lower_program(program: WebProgram, errors: Diagnostics) -> list[ast.stmt]:
    anchor = anchor_of(program.body)
    program.server.raw_bodies = raw_bodies(program)
    with errors.within():
        noted_middleware(program)
    generated: list[ast.stmt] = []
    for i, spec in enumerate(program.specs, 1):
        errors.shown.update(dict.fromkeys((f"{HANDLER}{i}", f"$route{i}", f"{GEN}{i}"), spec.route.func))
        with errors.within():
            generated += program.with_written_types(RouteWriter(program, spec, i).function())
    with errors.within():
        generated += lifespan_function(program, anchor)
    for app in program.apps:
        generated += runtime_functions(app, anchor)
    generated += late_functions(program.server, anchor, errors)
    layers, layered, firsts = list[ast.stmt](), set[str](), dict[int, int]()
    verdicts: dict[int, list[str]] = {}
    with errors.within():
        layers, layered, firsts = stacked_layers(program.apps, program.unit, anchor)
        verdicts = {app.index: socket_verdicts(app, program.unit, REQUEST) for app in program.apps}
    for app in program.apps[1:]:
        generated += built(mounted_source(program, app, firsts), anchor)
    for app in filter(picks_handler, program.apps):
        with errors.within():
            generated += built(status_source(program, app), anchor)
    generated += built(dispatch_source(program), anchor) + built(entry_source(program), anchor) + layers
    generated += built(socket_entry_source(program, verdicts), anchor)
    tasks = program.scheduled.source() if program.scheduled.used else ""
    prelude = built(prelude_text(program), anchor)
    generated += built(tasks, anchor) + built(program.state_source, anchor)
    kept = without_unused(kept_statements(program, layered), generated)
    index = after_imports(kept)
    return [*kept[:index], *prelude, *kept[index:], *generated]
