import ast
import copy
import math
import re
from collections.abc import Callable, Collection
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.natives import built
from typethon.middle.types import EXCEPTIONS, NONE, ancestors
from typethon.middle.web_model import (
    FORM_LIMIT_KEYS,
    Answer,
    Dependency,
    ModelField,
    ParamKind,
    Read,
    RouteParam,
    RouteSpec,
    Streaming,
    UrlRoute,
    WebApp,
    WebServer,
)
from typethon.syntax.astutil import (
    after_imports,
    anchor_of,
    called_name,
    keep_names,
    loaded_names,
    placed,
    source_text,
    string_literal,
    subscripts,
    tree_text,
    with_return,
)
from typethon.validate.function_rules import GENERATOR
from typethon.web.classify import embeds_body, flat_body
from typethon.web.generators import streamed_route
from typethon.web.gzip import GZIP_PRELUDE
from typethon.web.handlers import Handling, handler_of, socket_handler_of
from typethon.web.inline import Expansion, bound_names, expanded, typed, yield_of, yielded_name
from typethon.web.lifespan import reading
from typethon.web.middleware import CALL, call_name, installs, layer_name, stacked_layers, streams_live
from typethon.web.names import ENTRY, V, w
from typethon.web.params import ANY, BODY_KINDS, FORM_KINDS, Function, Unit, cache_key, is_mutable, leaf, written_return
from typethon.web.prelude import (
    BASE_PATH,
    EVENTS_PRELUDE,
    FILE_PRELUDE,
    MAKE_REQUEST,
    MIDDLEWARE_PRELUDE,
    PRELUDE,
    REQUEST_INIT,
    REQUEST_STATE,
    SECURITY,
    STREAM_PRELUDE,
    URL_PRELUDE,
)
from typethon.web.session import REQUEST_SESSION, SESSION_CLASS, SESSION_PRELUDE, check_session_calls
from typethon.web.socket_prelude import SOCKET_PRELUDE
from typethon.web.tasks import Scheduled

REQUEST = f"{V}request"
RESPONSE = f"{V}sub"
TASKS = f"{V}tasks"
SOCKET = f"{V}ws"
FAILURE = f"{V}e"
SWALLOWED = "a dependency with `yield` caught an exception and did not raise it again"
READ_ORDER = (
    (ParamKind.PATH,),
    (ParamKind.QUERY,),
    (ParamKind.HEADER,),
    (ParamKind.COOKIE,),
    BODY_KINDS,
)
READ_KINDS = tuple(kind for kinds in READ_ORDER for kind in kinds)
SPELLING = ("typing", "typing_extensions", "collections.abc", "contextlib")
IMPORTS = "import asyncio\nfrom typing import Self\nfrom typethon import inout, own\n"
GENERATOR_IMPORTS = "from collections.abc import AsyncIterator, Iterator\n"
STARTED = f"{w('started')}()\nawait asyncio.sleep({V}paused)\n"
BUILTIN_DEPTH = {"Exception": 0, "HTTPException": 1, "RequestValidationError": 2}
HTTP_ERRORS = ("HTTPException", "StarletteHTTPException")
LAYERED_APP = (
    "async def {inner}({request}: WebRequest) -> None:\n"
    "    {n}: int = {match}({request})\n"
    "{guarded}\n"
    "async def {call}({request}: WebRequest) -> WebResponse:\n"
    "    await {inner}({request})\n"
    "    return {taken}({request})\n"
    "async def {app}({request}: WebRequest, {n}: int) -> None:\n"
    "    try:\n"
    "        {made} = await {layer}({request})\n"
    "        {send}({request}, {made})\n"
    "    except Exception as {failure}:\n"
    "        {outer}\n"
)
SOCKET_ENTRY = f"{V}socket_entry"
MIDDLEWARE_NEEDS = {"SessionMiddleware": "session", "GZipMiddleware": "gzip"}
LIVE = "live"


@dataclass
class WebProgram:
    server: WebServer
    unit: Unit
    body: list[ast.stmt]
    scheduled: Scheduled
    reshaped: Collection[str] = ()
    module_state: list[ast.stmt] = field(default_factory=list)
    state_source: str = ""
    starting: list[ast.stmt] = field(default_factory=list)
    request_fields: str = ""
    needs: set[str] = field(default_factory=set)
    urls: dict[str, list[UrlRoute]] = field(default_factory=dict)
    inlined: set[str] = field(default_factory=set)
    life: list[Dependency] = field(default_factory=list)

    @property
    def app(self) -> WebApp:
        return self.server.app

    @property
    def apps(self) -> list[WebApp]:
        return self.server.apps

    def unit_function(self, name: str) -> Function:
        return self.unit.function(name)

    @property
    def specs(self) -> list[RouteSpec]:
        return self.server.specs

    def life_value(self, dep: Dependency) -> str:
        keys = [cache_key(d) for d in self.life]
        returns = dependency_type(running(dep), self.unit)
        return "None" if returns == "None" else reading(keys.index(cache_key(dep)))


@dataclass
class Enter:
    dep: Dependency
    ok: str | None
    var: str
    scope: str
    values: dict[str, str]


Step = str | Enter


def keyword_arguments(params: list[RouteParam], values: dict[str, str]) -> str:
    return ", ".join(f"{p.name}={values[p.name]}" for p in params)


def annotation_text(p: RouteParam) -> str:
    node = p.info.node
    assert isinstance(node, ast.arg) and node.annotation is not None
    return tree_text(node.annotation)


def awaited(call: str, is_async: bool) -> str:
    return f"await {call}" if is_async else call


def dependency_type(dep: Dependency, unit: Unit) -> str:
    if dep.returns is not None:
        return dep.returns
    target = unit.defs[dep.func]
    if isinstance(target, ast.ClassDef):
        return target.name
    returns = target.returns
    if returns is None or not dep.yields:
        return written_return(target)
    if not isinstance(returns, ast.Subscript):
        raise error_at(returns, Code.INVALID_RETURN_TYPE, GENERATOR)
    return source_text(subscripts(returns)[0])


def running(dep: Dependency) -> Dependency:
    return dep.override or dep


def can_fail(params: list[RouteParam]) -> bool:
    return any(p.kind in READ_KINDS or (p.depends is not None and can_fail(running(p.depends).params)) for p in params)


def kinds_of(params: list[RouteParam]) -> set[ParamKind]:
    below = [q for p in params if p.depends is not None for q in kinds_of(running(p.depends).params)]
    return {p.kind for p in params} | set(below)


class RouteWriter:
    def __init__(self, program: WebProgram, spec: RouteSpec, index: int) -> None:
        self.program = program
        self.spec = spec
        self.route = spec.route
        self.index = index
        self.steps: list[Step] = []
        self.count = 0
        self.cached: dict[str, str] = {}
        self.embed = False
        self.generated: list[ast.stmt] = []

    def put(self, text: str) -> None:
        self.steps.append(text)

    def name(self, prefix: str) -> str:
        self.count += 1
        return f"{V}{prefix}{self.count}"

    def function(self) -> list[ast.stmt]:
        flat = flat_body(self.route.params, self.route.dependencies)
        self.embed = embeds_body(flat, self.program.unit)
        params = [*self.route_dependencies(), *self.route.params]
        if self.route.websocket:
            self.put(f"{SOCKET}: WebSocket = WebSocket({w('ws_open')}({REQUEST}))")
        if ParamKind.RESPONSE in kinds_of(params):
            self.put(f"{RESPONSE}: WebResponse = WebResponse(b'', None, None)")
        if ParamKind.BACKGROUND in kinds_of(params):
            self.refuse_response_tasks()
            self.put(f"{TASKS}: WebTasks = WebTasks()")
        if self.limited():
            self.put(self.limits_text(bool(flat)))
        if flat:
            unread = f"raise HTTPException({w('refusal')}({REQUEST}), {w('refused')}({REQUEST}), None)"
            self.put(f"if not {w('body')}({REQUEST}, {self.body_mode(flat)}):\n    {unread}")
            self.put(f"if {w('count')}({REQUEST}) > 0:\n    {self.failure(False)}\n    return")
        values = self.solve(params)
        handler = self.handler()
        self.finish(params, values, isinstance(handler, ast.AsyncFunctionDef))
        head = f"async def {V}route{self.index}({REQUEST}: WebRequest) -> None: pass"
        [func] = built(head, self.route.node)
        assert isinstance(func, ast.AsyncFunctionDef)
        func.body = self.body(self.steps)
        return [*self.generated, handler, func]

    def limited(self) -> bool:
        return not self.route.websocket and (self.route.max_body is not None or bool(self.route.form_limits))

    def limits_text(self, reads: bool) -> str:
        given = dict(self.route.form_limits)
        sizes = [self.route.max_body, *(given.get(k) for k in FORM_LIMIT_KEYS)]
        shown = ", ".join(str(-1 if size is None else size) for size in sizes)
        return f"if not {w('limits')}({REQUEST}, {shown}, {reads}):\n    return"

    def refuse_response_tasks(self) -> None:
        nodes = ast.walk(self.program.unit_function(self.route.func))
        given = next((n for n in nodes if isinstance(n, ast.Call) and called_name(n) == "$background"), None)
        if given is not None:
            raise error_at(
                given,
                Code.INVALID_ARGUMENTS,
                "FastAPI runs the `background` of a returned response and drops the `BackgroundTasks` of its request",
                help_only("give every task to the response, or return the response without `background`"),
            )

    def handler(self) -> Function:
        program = self.program
        node = program.unit_function(self.route.func)
        if self.route.websocket:
            return socket_handler_of(node, self.spec, self.index)
        if self.spec.stream is not None:
            node = self.streamed(node, self.spec.stream)
        state, app = program.server.request_state, program.apps[self.spec.app]
        live = streams_live(program.app, program.unit, state) and (app is program.app or not app.middleware)
        handling = Handling(program.unit.models, program.reshaped, state, live, program.unit.defs)
        handling.typed = self.untyped_dependencies()
        made = handler_of(node, self.spec, self.index, handling)
        if handling.streams and program.app.middleware:
            program.needs.add(LIVE)
        program.inlined |= handling.inlined
        return made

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

    def body(self, steps: list[Step]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for i, step in enumerate(steps):
            if isinstance(step, Enter):
                return [*out, *self.entered(step, steps[i + 1 :])]
            out += built(step, self.route.node)
        return out

    def entered(self, step: Enter, rest: list[Step]) -> list[ast.stmt]:
        node = self.program.unit_function(step.dep.func)
        returns = dependency_type(step.dep, self.program.unit)
        inside = expanded(node, Expansion(step.scope, step.values, step.var, returns), lambda: self.body(rest))
        if step.ok is None:
            return inside
        [test] = built(f"if {step.ok}: pass", self.route.node)
        assert isinstance(test, ast.If)
        test.body = inside
        var = yielded_name(node, step.scope) or step.var
        unset = [] if returns == "None" else built(self.unset_text(var, returns, step.dep), self.route.node)
        test.orelse = [*unset, *self.body(rest)]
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
            value = f"{value} if {w('given')}({REQUEST}, {k}) else {source_text(p.info.default)}"
        self.put(f"{var}: {annotation_text(p)} = {value}")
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
        if ok is not None:
            self.put(f"{ok}: bool = {w('count')}({REQUEST}) == {before}")
        key = cache_key(dep)
        if dep.use_cache and key in self.cached:
            return self.cached[key]
        var = self.enter(used, ok, values)
        self.cached.setdefault(key, var)
        return var

    def enter(self, dep: Dependency, ok: str | None, values: dict[str, str]) -> str:
        returns, var = dependency_type(dep, self.program.unit), self.name("v")
        if dep.yields:
            scope = self.name("d")
            self.steps.append(Enter(dep, ok, var, scope, values))
            return yielded_name(self.program.unit_function(dep.func), scope) or var
        call = dependency_call(dep, values)
        if returns == "None":
            self.put(f"if {ok}:\n    {call}" if ok else call)
            return "None"
        self.put(f"{var}{typed(returns)} = {call} if {ok} else {w('unset')}()" if ok else f"{var} = {call}")
        return var

    def failure(self, raises: bool) -> str:
        if self.route.websocket:
            return f"raise WebSocketRequestValidationError({w('errors')}({REQUEST}))"
        if raises or "RequestValidationError" in self.program.apps[self.spec.app].handlers:
            return f"raise RequestValidationError({w('errors')}({REQUEST}), {w('body_json')}({REQUEST}))"
        return f"{w('invalid')}({REQUEST})"

    def handler_values(self, values: dict[str, str]) -> dict[str, str]:
        seen: set[str] = set()
        out: dict[str, str] = {}
        for p in self.route.params:
            value = values[p.name]
            repeated = value in seen and is_mutable(p.info.type)
            seen.add(value)
            out[p.name] = f"{w('copy')}({value})" if repeated else value
        return out

    def after_call(self, params: list[RouteParam]) -> list[str]:
        lines = []
        if ParamKind.RESPONSE in kinds_of(params):
            lines.append(f"{w('merge')}({REQUEST}, {RESPONSE}, {self.index - 1})")
        if ParamKind.BACKGROUND in kinds_of(params):
            lines.append(f"if len({TASKS}.order) > 0:\n    asyncio.create_task({V}run_tasks({TASKS}))")
        self.program.server.answers.append(Answer(self.spec))
        return lines

    def finish(self, params: list[RouteParam], values: dict[str, str], streams: bool) -> None:
        shared = self.program.server.request_state
        passed = [p for p in self.route.params if not (shared and p.kind is ParamKind.REQUEST)]
        given = keyword_arguments(passed, self.handler_values(values))
        lead = "" if self.route.websocket else f"{REQUEST}{', ' if given else ''}"
        call = awaited(f"{V}handler{self.index}({lead}{given})", self.route.is_async or streams)
        lines = [call, *([] if self.route.websocket else self.after_call(params))]
        if can_fail(params):
            failed = self.failure(any(isinstance(step, Enter) for step in self.steps))
            rest = "".join(f"\n    {line}" for text in lines for line in text.split("\n"))
            self.put(f"if {w('count')}({REQUEST}) > 0:\n    {failed}\nelse:{rest}")
        else:
            self.put("\n".join(lines))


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


def route_lines(app: WebApp, depth: str) -> list[str]:
    n = f"{V}n"
    lines = numbered([app.first + 1 + i for i, r in enumerate(app.routes) if not r.websocket], depth)
    return [*lines, f"{depth}if {n} < 0:", f"{depth}    raise {V}refused({REQUEST}, {n})"]


def dispatch_source(program: WebProgram) -> str:
    n = f"{V}n"
    lines = [f"async def {V}dispatch({REQUEST}: WebRequest) -> None:", f"    {n}: int = {w('match')}({REQUEST})"]
    for app in program.apps[1:]:
        lines += [
            f"    if {w('scope')}({REQUEST}) == {app.index}:",
            f"        await {V}app{app.index}({REQUEST}, {n})",
            "        return",
        ]
    return "\n".join([*lines, *route_lines(program.app, "    ")]) + "\n"


def depth(name: str, unit: Unit, seen: tuple[str, ...] = ()) -> int:
    node = unit.defs.get(name)
    if isinstance(node, ast.ClassDef) and node.bases and name not in seen:
        return 1 + depth(leaf(node.bases[0]) or "Exception", unit, (*seen, name))
    return BUILTIN_DEPTH.get(name, len(ancestors(name, {})) - 2 if name in EXCEPTIONS else 1)


def handler_call(program: WebProgram, function: str) -> str:
    node = program.unit.defs[function]
    call = awaited(f"{function}({REQUEST}, {FAILURE})", isinstance(node, ast.AsyncFunctionDef))
    return f"{w('send')}({REQUEST}, {call})"


def handler_expressions(program: WebProgram, app: WebApp) -> dict[str, str]:
    found = {
        "HTTPException": f"{V}http_answer({REQUEST}, {FAILURE})",
        "RequestValidationError": f"{w('invalid')}({REQUEST})",
        "Exception": f"{w('server_error')}({REQUEST}, str({FAILURE}))",
    }
    for name, function in app.handlers.items():
        found[name] = handler_call(program, function)
    return found


def exception_handlers(program: WebProgram, app: WebApp) -> list[tuple[str, str]]:
    found = handler_expressions(program, app)
    if app.statuses:
        found["HTTPException"] = f"await {V}status{app.index}({REQUEST}, {FAILURE})"
    return sorted(found.items(), key=lambda item: -depth(item[0], program.unit))


def is_http_error(name: str, unit: Unit, seen: tuple[str, ...] = ()) -> bool:
    node = unit.defs.get(name)
    if not isinstance(node, ast.ClassDef) or name in seen:
        return False
    parents = [leaf(base) for base in node.bases]
    return any(p in HTTP_ERRORS or (p is not None and is_http_error(p, unit, (*seen, name))) for p in parents)


def status_source(program: WebProgram, app: WebApp) -> str:
    for name in app.handlers:
        if is_http_error(name, program.unit):
            raise error_at(
                program.unit.defs[name],
                Code.INVALID_ARGUMENTS,
                f"`{name}` is a kind of `HTTPException`, and a handler for a status code runs before its handler",
                help_only("give one handler for the status codes and the class, or none for the class"),
            )
    lines = [f"async def {V}status{app.index}({REQUEST}: WebRequest, {FAILURE}: HTTPException) -> None:"]
    for i, (code, function) in enumerate(app.statuses.items()):
        test = f"    {'elif' if i else 'if'} {FAILURE}.status_code == {code}:"
        lines += [test, f"        {handler_call(program, function)}"]
    lines += ["    else:", f"        {handler_expressions(program, app)['HTTPException']}"]
    return "\n".join(lines) + "\n"


def socket_entry_source(program: WebProgram) -> str:
    numbers = [i for i, spec in enumerate(program.specs, 1) if spec.route.websocket]
    lines = [f"async def {SOCKET_ENTRY}({REQUEST}: WebRequest) -> None:", "    try:"]
    lines += [f"        {V}n: int = {w('match')}({REQUEST})", *numbered(numbers, "        ")]
    lines += [
        f"    except WebSocketRequestValidationError as {FAILURE}:",
        f"        {w('ws_abort')}({REQUEST}, 1008, '')",
    ]
    lines += [
        f"    except WebSocketException as {FAILURE}:",
        f"        {w('ws_abort')}({REQUEST}, {FAILURE}.code, {FAILURE}.reason)",
    ]
    lines += [f"    except Exception as {FAILURE}:", f"        {w('ws_fail')}({REQUEST}, str({FAILURE}))"]
    return "\n".join(lines) + "\n"


def app_source(program: WebProgram, app: WebApp) -> str:
    head = f"async def {V}app{app.index}({REQUEST}: WebRequest, {V}n: int) -> None:"
    return "\n".join([head, *guarded_lines(route_lines(app, "        "), exception_handlers(program, app))]) + "\n"


def guarded_lines(run: list[str], handlers: list[tuple[str, str]]) -> list[str]:
    lines = ["    try:", *run]
    lines += [f"        if not {w('answered')}({REQUEST}):", f"            raise RuntimeError({SWALLOWED!r})"]
    for name, expression in handlers:
        lines += [f"    except {name} as {FAILURE}:", f"        {expression}"]
    return lines


def mounted_source(program: WebProgram, app: WebApp, firsts: dict[int, int]) -> str:
    if app.index in firsts:
        return layered_app_source(program, app, firsts[app.index])
    return app_source(program, app)


def layered_app_source(program: WebProgram, app: WebApp, first: int) -> str:
    handlers = exception_handlers(program, app)
    [outer] = [expression for name, expression in handlers if name == "Exception"]
    inner = [handler for handler in handlers if handler[0] != "Exception"]
    return LAYERED_APP.format(
        guarded="\n".join(guarded_lines(route_lines(app, "        "), inner)),
        outer=outer,
        request=REQUEST,
        failure=FAILURE,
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


def called_inner(program: WebProgram) -> list[str]:
    if LIVE not in program.needs:
        return [f"    await {V}inner({REQUEST})"]
    return [
        f"    await {w('run_inner')}({REQUEST})",
        f"    if not {w('ran')}({REQUEST}):",
        f"        await {V}inner({REQUEST})",
    ]


def entry_source(program: WebProgram) -> str:
    handlers = exception_handlers(program, program.app)
    run = [f"        await {V}dispatch({REQUEST})"]
    head = f"async def {V}{ENTRY}({REQUEST}: WebRequest) -> None:"
    if has_sockets(program):
        head += f"\n    if {w('ws_is')}({REQUEST}):\n        await {SOCKET_ENTRY}({REQUEST})\n        return"
    if not program.app.middleware:
        return "\n".join([head, *guarded_lines(run, handlers)]) + "\n"
    inner = [h for h in handlers if h[0] != "Exception"]
    [outer] = [h for h in handlers if h[0] == "Exception"]
    lines = [f"async def {V}inner({REQUEST}: WebRequest) -> None:", *guarded_lines(run, inner)]
    lines += [f"async def {CALL}({REQUEST}: WebRequest) -> WebResponse:", *called_inner(program)]
    lines += [f"    return {V}taken({REQUEST})", head, "    try:"]
    lines += [f"        {V}made = await {V}layer0({REQUEST})", f"        {w('send')}({REQUEST}, {V}made)"]
    return "\n".join([*lines, f"    except Exception as {FAILURE}:", f"        {outer[1]}"]) + "\n"


def lifespan_function(program: WebProgram, anchor: ast.AST) -> list[ast.stmt]:
    app = program.app
    if app.lifespan is None and not app.startup and not app.shutdown and not program.starting and not program.life:
        return []
    [func] = built(f"async def {V}lifespan() -> None: pass", anchor)
    assert isinstance(func, ast.AsyncFunctionDef)
    if app.lifespan is None:

        def inner() -> list[ast.stmt]:
            return [
                *event_calls(program, app.startup, anchor),
                *paused(anchor),
                *event_calls(program, app.shutdown, anchor),
            ]

        func.body = [*program.starting, *started_dependencies(program, 0, anchor, inner)]
        return [func]
    node = copy.deepcopy(program.unit_function(app.lifespan))
    node.args = ast.arguments([], [], None, [], [], None, [])
    if yield_of(node) is not None:
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a lifespan that yields state is not supported yet")

    def wrapped() -> list[ast.stmt]:
        return expanded(node, Expansion(f"{V}life", {}, "", "None"), lambda: paused(anchor))

    func.body = [*program.starting, *started_dependencies(program, 0, anchor, wrapped)]
    return [func]


def dependency_call(dep: Dependency, values: dict[str, str]) -> str:
    return awaited(f"{dep.call or dep.func}({keyword_arguments(dep.params, values)})", dep.is_async)


def started_dependencies(
    program: WebProgram, index: int, anchor: ast.AST, inner: Callable[[], list[ast.stmt]]
) -> list[ast.stmt]:
    if index == len(program.life):
        return inner()
    dep, stored = program.life[index], reading(index)
    values = {p.name: program.life_value(p.depends) for p in dep.params if p.depends is not None}
    returns = dependency_type(dep, program.unit)

    def following() -> list[ast.stmt]:
        return started_dependencies(program, index + 1, anchor, inner)

    if not dep.yields:
        call = dependency_call(dep, values)
        return [*built(call if returns == "None" else f"{stored} = {call}", anchor), *following()]
    node = program.unit_function(dep.func)
    scope, var = f"{V}ld{index}", f"{V}lv{index}"
    held = yielded_name(node, scope) or var

    def later() -> list[ast.stmt]:
        save = [] if returns == "None" else built(f"{stored} = {held}", anchor)
        return [*save, *following()]

    return expanded(node, Expansion(scope, values, var, returns), later)


def paused(at: ast.AST) -> list[ast.stmt]:
    stmts = built(STARTED, at)
    for stmt in stmts:
        for n in ast.walk(stmt):
            if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == "$paused":
                n.args = [placed(ast.Constant(math.nan), n)]
    return stmts


def event_calls(program: WebProgram, names: list[str], at: ast.AST) -> list[ast.stmt]:
    calls = [awaited(f"{n}()", isinstance(program.unit.defs[n], ast.AsyncFunctionDef)) for n in names]
    return built("\n".join(calls), at)


def referenced(body: list[ast.stmt]) -> set[str]:
    names: set[str] = set()
    for stmt in body:
        found = loaded_names(stmt)
        names |= found - ({stmt.name, *bound_names(stmt)} if isinstance(stmt, Function) else set())
    return names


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
        kept = [n for n in program.body if not (isinstance(n, Function) and n.name in dropped)]
        dropped -= referenced(kept)
    return kept


def used_words(body: list[ast.stmt]) -> set[str]:
    nodes = [n for s in body if not isinstance(s, ast.ImportFrom) for n in ast.walk(s)]
    names = {n.id for n in nodes if isinstance(n, ast.Name)}
    texts = [string_literal(n) for n in nodes if isinstance(n, ast.expr)]
    return names | {word for text in texts if text for word in re.findall(r"[A-Za-z_]\w*", text)}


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
        text = text.replace(BASE_PATH, f'ttw__web_part(self, 3), {root + "/"!r}, "")')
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
    return "".join(parts)


def noted_middleware(program: WebProgram) -> None:
    for kind, need in MIDDLEWARE_NEEDS.items():
        if any(installs(app, program.unit, kind) for app in program.apps):
            program.needs.add(need)
    if "session" in program.needs:
        program.server.request_state = True
        check_session_calls(program.body)


def runtime_functions(app: WebApp, anchor: ast.stmt) -> list[ast.stmt]:
    found: list[ast.stmt] = []
    for key, expression in app.runtime.items():
        [made] = built(f"def {V}text_{app.index}_{key}() -> str:\n    return ''\n", anchor)
        found.append(with_return(made, copy.deepcopy(expression)))
    return found


def lower_program(program: WebProgram, errors: Diagnostics) -> list[ast.stmt]:
    anchor = anchor_of(program.body)
    with errors.within():
        noted_middleware(program)
    generated: list[ast.stmt] = []
    for i, spec in enumerate(program.specs, 1):
        with errors.within():
            generated += RouteWriter(program, spec, i).function()
    with errors.within():
        generated += lifespan_function(program, anchor)
    for app in program.apps:
        generated += runtime_functions(app, anchor)
    layers: list[ast.stmt] = []
    layered: set[str] = set()
    firsts: dict[int, int] = {}
    with errors.within():
        layers, layered, firsts = stacked_layers(program.apps, program.unit, anchor)
    for app in program.apps[1:]:
        generated += built(mounted_source(program, app, firsts), anchor)
    for app in (a for a in program.apps if a.statuses):
        with errors.within():
            generated += built(status_source(program, app), anchor)
    generated += built(dispatch_source(program), anchor) + built(entry_source(program), anchor) + layers
    if has_sockets(program):
        generated += built(socket_entry_source(program), anchor)
    tasks = program.scheduled.source() if program.scheduled.used else ""
    prelude = built(prelude_text(program), anchor)
    generated += built(tasks, anchor) + built(program.state_source, anchor)
    kept = without_unused(kept_statements(program, layered), generated)
    index = after_imports(kept)
    return [*kept[:index], *prelude, *kept[index:], *generated]
