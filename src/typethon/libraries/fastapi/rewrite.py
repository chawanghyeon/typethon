import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.libraries.fastapi.classify import rewrite_signature
from typethon.libraries.fastapi.docs import DOCS_PARAMS, docs_html
from typethon.libraries.fastapi.handlers import JsonText, NativeJson
from typethon.libraries.fastapi.names import CANONICAL, CHANGED, V, intrinsic_call
from typethon.libraries.fastapi.options import ROUTE_HANDLER_FIX
from typethon.libraries.fastapi.params import MARKERS, Function, Literals, Unit, keywords, leaf
from typethon.libraries.fastapi.program import WebProgram
from typethon.libraries.fastapi.serving import GUARD_ADVICE, NEVER_SERVED, SERVED_ONLY, starts
from typethon.libraries.fastapi.stream import collected, makes_async
from typethon.libraries.fastapi.tasks import Scheduled
from typethon.libraries.fastapi.urls import Urls, lower_url_call
from typethon.libraries.fastapi.web_model import STAND_IN, Dependency, ParamKind, RouteParam
from typethon.middle.function_names import UNKNOWN
from typethon.middle.natives import built
from typethon.syntax.arguments import fixed_parameters, given_arguments
from typethon.syntax.astutil import placed, source_text, write_as
from typethon.syntax.calls import awaited_call, calls_within, method_call, visit_arguments
from typethon.syntax.contracts import mode_of
from typethon.syntax.expressions import is_none, named, string_literal
from typethon.syntax.flow import has_yield
from typethon.syntax.made_names import made_name
from typethon.syntax.new_nodes import called, called_method, loaded, subscripted
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import caught_classes
from typethon.syntax.walk import Transformer, nodes_in, own_nodes, walk
from typethon.validate.exception_classes import base_initializer

RESPONSE_PARAMS = {
    "Response": ("content", "status_code", "headers", "media_type", "background"),
    "JSONResponse": ("content", "status_code", "headers", "media_type", "background"),
    "HTMLResponse": ("content", "status_code", "headers", "media_type", "background"),
    "PlainTextResponse": ("content", "status_code", "headers", "media_type", "background"),
    "RedirectResponse": ("url", "status_code", "headers", "background"),
    "StreamingResponse": ("content", "status_code", "headers", "media_type", "background"),
    "FileResponse": (
        "path",
        "status_code",
        "headers",
        "media_type",
        "background",
        "filename",
        "stat_result",
        "content_disposition_type",
    ),
}
HTTP_ERRORS = {"HTTPException": False, "StarletteHTTPException": True}
BROAD_ERRORS = ("StarletteHTTPException", "Exception", "BaseException")
SOCKET_JSON = ("receive_json", "send_json")
SOCKET_ITERS = {"iter_text": "receive_text", "iter_bytes": "receive_bytes"}
DEFAULT_STATUS = {"RedirectResponse": 307}
DOCS_PAGE = (
    "writes a documentation page where it is called, so it is only supported as a call",
    "call it in a route with arguments known when the program is compiled",
)
EVENT_FIELDS = ("data", "raw_data", "event", "id", "retry", "comment")
EVENT_PARAMS = {"id": "ident"}
REFUSED = {
    "run_in_threadpool": ("runs a function on a thread", "call the function, or make it an `async def`"),
    "EventSourceResponse": (
        "answers server-sent events as the `response_class` of a route that yields",
        "give the route `response_class=EventSourceResponse`, or return a `StreamingResponse` of `text/event-stream`",
    ),
    "ServerSentEvent": (
        "is lowered where `yield ServerSentEvent(...)` writes it, so a variable, argument or return type of it",
        "write the event where the route yields it",
    ),
    "Jinja2Templates": ("renders a template at run time", "answer with `HTMLResponse` and an f-string"),
    "get_openapi": (
        "builds the OpenAPI document when the program runs",
        "give `title`, `version`, `description`, `openapi_tags` and `servers` to `FastAPI(...)`",
    ),
    "get_swagger_ui_html": DOCS_PAGE,
    "get_redoc_html": DOCS_PAGE,
    "get_swagger_ui_oauth2_redirect_html": DOCS_PAGE,
    "UJSONResponse": (
        "made by hand writes each `/` of its text as an escaped slash",
        "write `response_class=UJSONResponse` on the route, or use `JSONResponse`",
    ),
}
CUSTOM_RESPONSE = (
    "renders its content when the program runs, and typethon writes each answer as it compiles",
    "answer with `Response(content=..., media_type=...)`, or `JSONResponse`",
)
REFUSED_BASES = {
    "Request": (
        "changes how each request is read when the program runs, and typethon reads requests as it compiles",
        'write the change as `@app.middleware("http")`',
    ),
    "APIRoute": (
        "builds the handler of each route when the program runs, and typethon works the routes out when it compiles",
        ROUTE_HANDLER_FIX,
    ),
    **{name: CUSTOM_RESPONSE for name in RESPONSE_PARAMS},
}
OPENAPI_PARTS = (
    "give `title`, `version`, `summary`, `description`, `openapi_tags` and `servers` to `FastAPI(...)`, and what one "
    "route adds to its `openapi_extra`"
)
ROUTER_FIXED = "the router is fixed when the program is compiled"
APP_INTERNALS = {
    "routes": "the routes are fixed when the program is compiled",
    "router": ROUTER_FIXED,
    "dependency_overrides": "write `app.dependency_overrides[f] = g` at the top of the module",
    "openapi": "the document is made when the program is compiled; read it from `/openapi.json` of the running server",
    "openapi_schema": f"take out the function that builds it and the line that sets `openapi`; {OPENAPI_PARTS}",
}
OPENAPI_ASSIGNED = f"take out this line and the function it names; {OPENAPI_PARTS}"
ROUTER_INTERNALS = {
    "routes": APP_INTERNALS["routes"],
    "route_class": f"take out this line, and {ROUTE_HANDLER_FIX}",
    "lifespan_context": "write `lifespan=` in `FastAPI(...)`",
}
QUERY_READS = ("multi_items", "getlist")
SCOPE_KEYS = ("root_path", "path", "method", "type", "scheme")
MEDIA = {
    "HTMLResponse": "text/html",
    "PlainTextResponse": "text/plain",
    "JSONResponse": "application/json",
    "Response": None,
    "RedirectResponse": None,
    "StreamingResponse": None,
    "FileResponse": None,
}
REQUEST = "$request"


def json_read(e: ast.expr) -> ast.Attribute | None:
    call = awaited_call(e)
    if call is None or call.args or call.keywords or not isinstance(call.func, ast.Attribute):
        return None
    return call.func if call.func.attr == "json" else None


def method_name(e: ast.expr) -> str:
    found = method_call(e)
    return "" if found is None else found[1].attr


def socket_mode(call: ast.Call, taken: int) -> str:
    modes = [*call.args[taken:], *(k.value for k in call.keywords if k.arg == "mode")]
    text = string_literal(modes[0]) if len(modes) == 1 else None
    stray = [k for k in call.keywords if k.arg != "mode"]
    if len(call.args) < taken or stray or len(modes) > 1 or (modes and text not in ("text", "binary")):
        raise error_at(call, Code.INVALID_ARGUMENTS, '`mode` is the text "text" or "binary"')
    return text or "text"


def scope_keys(node: ast.expr, what: str) -> CompileError:
    keys = ", ".join(f"`{key}`" for key in SCOPE_KEYS)
    return error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{what}` has the keys {keys} here")


def scope_read(node: ast.Call) -> None:
    func = node.func
    if not (isinstance(func, ast.Attribute) and func.attr == "get" and isinstance(func.value, ast.Attribute)):
        return
    key = string_literal(node.args[0]) if node.args else None
    if func.value.attr == "scope" and key not in SCOPE_KEYS:
        raise scope_keys(node, "request.scope.get(...)")


def named_methods(body: list[ast.stmt]) -> set[str]:
    found: set[str] = set()
    for stmt in body:
        found |= {n.name for n in walk(stmt) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)}
    return found


def internal_advice(node: ast.Attribute, apps: Container[str]) -> str | None:
    owner = node.value
    if named(owner, apps):
        assigned = node.attr == "openapi" and isinstance(node.ctx, ast.Store)
        return OPENAPI_ASSIGNED if assigned else APP_INTERNALS.get(node.attr)
    if isinstance(owner, ast.Attribute) and owner.attr == "router" and named(owner.value, apps):
        return ROUTER_INTERNALS.get(node.attr, ROUTER_FIXED)
    return None


def query_read(call: ast.Call) -> None:
    read = call.func
    table = read.value if isinstance(read, ast.Attribute) and read.attr in QUERY_READS else None
    if isinstance(read, ast.Attribute) and isinstance(table, ast.Attribute) and table.attr == "query_params":
        read.attr, read.value = made_name(f"ttw__{read.attr}"), table.value


class Names(Transformer):
    def __init__(self, unit: Unit, routes: set[str], needs: set[str], own: set[str], errors: Diagnostics) -> None:
        self.unit = unit
        self.errors = errors
        self.routes = routes
        self.needs = needs
        self.current: str | None = None
        self.stack: list[Function] = []
        self.http_error: bool | None = None
        self.http_errors: dict[str, bool] = {}
        self.starlette = False
        self.own = own
        self.urls = Urls({}, "", own, needs)
        self.scheduled = Scheduled(unit)
        self.returned: set[int] = set()
        self.literals = Literals(unit)
        self.unset: set[int] = set()
        self.responses: set[str] = set()
        self.refused_start = False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return self.within(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.stmt:
        return self.within(node)

    def within(self, node: Function) -> Function:
        if node.name in self.routes and has_yield(own_nodes(node)):
            node.returns = None
        outer, responses = self.current, self.responses
        self.current = outer or node.name
        given = own_parameters(node.args)
        self.responses = responses - {a.arg for a in given} | {a.arg for a in given if id(a) in self.unset}
        self.stack.append(node)
        self.generic_visit(node)
        self.stack.pop()
        self.current, self.responses = outer, responses
        return node

    def web_leaf(self, node: ast.expr) -> str | None:
        return self.unit.imports.web_name(node)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id.startswith(V):
            return placed(ast.Name(made_name(node.id), node.ctx), node)
        leaf = self.web_leaf(node)
        return node if leaf is None else self.canonical(node, leaf)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        advice = internal_advice(node, self.urls.routes)
        if advice is not None:
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                f"`{source_text(node)}` is not available: a web program is compiled with its routes",
                help_only(advice),
            )
        status = self.unit.imports.status(node)
        if status is not None:
            return placed(ast.Constant(status), node)
        if node.attr == "status_code" and isinstance(node.value, ast.Name) and node.value.id in self.responses:
            made = placed(ast.Attribute(node.value, "$given_status", node.ctx), node)
            write_as(made, node)
            return made
        leaf = self.web_leaf(node)
        if leaf is None:
            self.generic_visit(node)
            return node
        return self.canonical(node, leaf)

    def canonical(self, node: ast.expr, leaf: str) -> ast.expr:
        if self.literals.apps.keys() == {STAND_IN} and leaf in ("FastAPI", "Depends", "Security", *MARKERS):
            return loaded(UNKNOWN, node)
        if leaf in REFUSED:
            what, fix = REFUSED[leaf]
            raise error_at(
                node, Code.UNSUPPORTED_SYNTAX, f"`{source_text(node)}` {what}, which is not supported", help_only(fix)
            )
        if leaf not in CANONICAL:
            with self.errors.within():
                raise error_at(
                    node,
                    Code.UNSUPPORTED_SYNTAX,
                    f"`{source_text(node)}` is not supported here: it marks a route parameter, or is not available yet",
                )
            return loaded(UNKNOWN, node)
        return placed(ast.Name(CANONICAL[leaf], ast.Load()), node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        value = node.value
        if isinstance(value, ast.Attribute) and value.attr == "scope" and string_literal(node.slice) not in SCOPE_KEYS:
            raise scope_keys(node, "request.scope[...]")
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        scope_read(node)
        query_read(node)
        leaf = self.web_leaf(node.func)
        if leaf is not None and leaf in HTTP_ERRORS:
            return called("HTTPException", self.http_arguments(node, HTTP_ERRORS[leaf]), node)
        if leaf == "jsonable_encoder":
            return self.encoded_value(node)
        lowered = self.lowered_call(node, leaf)
        if lowered is not None:
            return lowered
        if self.http_error is not None and base_initializer(node):
            node.args, node.keywords = self.http_arguments(node, self.http_error), []
            return node
        if leaf not in RESPONSE_PARAMS:
            self.generic_visit(node)
            return node
        assert leaf is not None
        return self.response_call(node, leaf)

    def started_elsewhere(self, node: ast.Call) -> ast.expr:
        if self.refused_start:
            return called(UNKNOWN, [], node)
        raise error_at(node, Code.INVALID_ENTRY_POINT, SERVED_ONLY, GUARD_ADVICE)

    def visit_Yield(self, node: ast.Yield) -> ast.expr:
        call = node.value
        if isinstance(call, ast.Call) and self.web_leaf(call.func) == "ServerSentEvent":
            node.value = self.event_call(call)
            return node
        self.generic_visit(node)
        return node

    def event_call(self, node: ast.Call) -> ast.expr:
        self.needs.add("events")
        given = given_arguments(node, EVENT_FIELDS, "ServerSentEvent")
        data = given.get("data")
        parts = {
            EVENT_PARAMS.get(name, name): self.visit(value)
            for name, value in given.items()
            if name != "data" or not is_none(value)
        }
        if data is not None and not is_none(data):
            parts["data"] = intrinsic_call("line", [parts["data"], placed(ast.Constant(1), node)], node)
        names = [EVENT_PARAMS.get(name, name) for name in EVENT_FIELDS]
        parts |= {name: placed(ast.Constant(None), node) for name in names if name not in parts}
        return called("$sse_event", [], node, **parts)

    def lowered_call(self, node: ast.Call, leaf: str | None) -> ast.expr | None:
        if leaf in ("BackgroundTask", "BackgroundTasks"):
            return self.task_value(node, leaf)
        if leaf in DOCS_PARAMS:
            return self.docs_response(node, leaf)
        if self.stack and starts(node, self.unit):
            return self.started_elsewhere(node)
        return lower_url_call(node, self.urls, self.visit)

    def docs_response(self, node: ast.Call, leaf: str) -> ast.expr:
        page = placed(ast.Constant(docs_html(node, leaf, self.literals)), node)
        status = placed(ast.Constant(200), node)
        media = placed(ast.Constant(MEDIA["HTMLResponse"]), node)
        parts = {"body": encoded(page), "status_code": status, "media_type": media}
        return called("$made_response", [], node, **parts, headers=placed(ast.Constant(None), node))

    def task_value(self, node: ast.Call, leaf: str) -> ast.expr:
        self.scheduled.used = True
        if leaf == "BackgroundTasks":
            if node.args or node.keywords:
                raise error_at(node, Code.INVALID_ARGUMENTS, "`BackgroundTasks()` is made empty, and `add_task` adds")
            return called("WebTasks", [], node)
        if not node.args:
            raise error_at(node, Code.INVALID_ARGUMENTS, "`BackgroundTask` takes the function, then its arguments")
        self.scheduled.after = True
        visit_arguments(self, node)
        number, made = self.scheduled.call_of(node)
        return called(f"$task{number}", [made], node)

    def visit_Return(self, node: ast.Return) -> ast.stmt:
        if isinstance(node.value, ast.Call) and self.web_leaf(node.value.func) in RESPONSE_PARAMS:
            self.returned.add(id(node.value))
        self.generic_visit(node)
        return node

    def encoded_value(self, node: ast.Call) -> ast.expr:
        given = dict(zip(("obj",), node.args, strict=False)) | keywords(node)
        if "obj" not in given or len(node.args) > 1 or len(given) > 1:
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                "`jsonable_encoder` takes the value alone here: its options change what is written",
            )
        return intrinsic_call("encode", [self.visit(given["obj"])], node)

    def http_arguments(self, node: ast.Call, starlette: bool) -> list[ast.expr]:
        names = ("status_code", "detail", "headers")
        given = dict(zip(names, node.args, strict=False)) | keywords(node)
        unknown = [name for name in given if name not in names]
        if unknown or "status_code" not in given:
            raise error_at(node, Code.INVALID_ARGUMENTS, "`HTTPException` takes `status_code`, `detail` and `headers`")
        none = placed(ast.Constant(None), node)
        detail = self.json_text(self.visit(given.get("detail", none)))
        headers = self.visit(given.get("headers", none))
        return [self.visit(given["status_code"]), detail, headers, placed(ast.Constant(starlette), node)]

    def visit_Try(self, node: ast.Try) -> ast.Try:
        for i, handler in enumerate(node.handlers if self.starlette else []):
            if handler.type is not None and "HTTPException" in self.caught(handler):
                self.pass_starlette(handler, node.handlers[i + 1 :])
        self.generic_visit(node)
        return node

    def caught(self, handler: ast.ExceptHandler) -> list[str]:
        if handler.type is None:
            return ["Exception"]
        return [self.web_leaf(part) or leaf(part) or "" for part in caught_classes(handler)]

    def pass_starlette(self, handler: ast.ExceptHandler, later: list[ast.ExceptHandler]) -> None:
        if any(name in BROAD_ERRORS for name in self.caught(handler)):
            return
        if isinstance(handler.type, ast.Tuple) or any(name in BROAD_ERRORS for h in later for name in self.caught(h)):
            raise error_at(
                handler,
                Code.UNSUPPORTED_SYNTAX,
                "`HTTPException` does not catch the `HTTPException` of starlette, which this program also raises",
                help_only("catch `starlette.exceptions.HTTPException` here, or raise only the one of `fastapi`"),
            )
        name = handler.name or f"{V}http"
        handler.name = made_name(name)
        handler.body = [*built(f"if {name}.ttw__starlette:\n    raise", handler), *handler.body]

    def http_kind(self, base: ast.expr) -> bool | None:
        return HTTP_ERRORS.get(self.web_leaf(base) or "", self.http_errors.get(leaf(base) or ""))

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        for base in node.bases:
            if self.web_leaf(base) in REFUSED_BASES:
                what, fix = REFUSED_BASES[str(self.web_leaf(base))]
                raise error_at(
                    base, Code.UNSUPPORTED_SYNTAX, f"a subclass of `{source_text(base)}` {what}", help_only(fix)
                )
        outer = self.http_error
        found = [kind for kind in map(self.http_kind, node.bases) if kind is not None]
        self.http_error = found[0] if found else None
        self.http_errors |= {node.name: found[0]} if found else {}
        self.generic_visit(node)
        self.http_error = outer
        return node

    def json_text(self, e: ast.expr) -> ast.expr:
        return NativeJson().text(e)

    def visit_Await(self, node: ast.Await) -> ast.expr:
        reader = json_read(node)
        if reader is not None:
            return intrinsic_call("request_json", [self.visit(reader.value)], node)
        name = method_name(node.value)
        if isinstance(node.value, ast.Call) and name in SOCKET_JSON and name not in self.own:
            return self.socket_json(node, node.value)
        self.generic_visit(node)
        return node

    def awaited_call(self, socket: ast.expr, method: str, args: list[ast.expr], at: ast.AST) -> ast.Await:
        return placed(ast.Await(called_method(socket, method, args, at)), at)

    def socket_json(self, node: ast.Await, call: ast.Call) -> ast.expr:
        assert isinstance(call.func, ast.Attribute)
        socket = self.visit(call.func.value)
        if call.func.attr == "send_json":
            return self.send_json(node, call, socket)
        binary = socket_mode(call, 0) == "binary"
        received = self.awaited_call(socket, "receive_bytes" if binary else "receive_text", [], node)
        text: ast.expr = received
        if binary:
            text = called_method(received, "decode", [], node)
        return intrinsic_call("ws_json", [text], node)

    def send_json(self, node: ast.Await, call: ast.Call, socket: ast.expr) -> ast.expr:
        if not call.args:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`send_json` takes the value to send")
        binary = socket_mode(call, 1) == "binary"
        data = self.json_text(self.visit(call.args[0]))
        if binary:
            data = encoded(data)
        return self.awaited_call(socket, "send_bytes" if binary else "send_text", [data], node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> ast.stmt:
        name = method_name(node.iter)
        if name == "iter_json":
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                "`iter_json` is not supported yet",
                help_only("loop with `while True:` and `data: T = await websocket.receive_json()`"),
            )
        self.generic_visit(node)
        call = node.iter
        if name not in SOCKET_ITERS or not isinstance(call, ast.Call) or call.args or call.keywords or node.orelse:
            return node
        socket = call.func.value if isinstance(call.func, ast.Attribute) else None
        if not isinstance(node.target, ast.Name) or not isinstance(socket, ast.Name):
            return node
        return self.receiving(node, socket, SOCKET_ITERS[name])

    def receiving(self, node: ast.AsyncFor, socket: ast.Name, method: str) -> ast.stmt:
        assert isinstance(node.target, ast.Name)
        target = placed(ast.Name(node.target.id, ast.Store()), node.target)
        received = self.awaited_call(loaded(socket.id, socket), method, [], node)
        leave = placed(ast.ExceptHandler(loaded("WebSocketDisconnect", node), None, [placed(ast.Break(), node)]), node)
        guard = placed(ast.Try([placed(ast.Assign([target], received), node)], [leave], [], []), node)
        return placed(ast.While(placed(ast.Constant(True), node), [guard, *node.body], []), node)

    def arguments(self, node: ast.Call, name: str) -> dict[str, ast.expr]:
        found = given_arguments(node, RESPONSE_PARAMS[name], name)
        if "background" in found and id(node) not in self.returned:
            raise error_at(
                found["background"],
                Code.UNSUPPORTED_SYNTAX,
                "a response takes `background` where it is returned: `return Response(..., background=tasks)`",
            )
        if "stat_result" in found:
            raise error_at(found["stat_result"], Code.UNSUPPORTED_SYNTAX, "`stat_result` is read from the file itself")
        return {key: self.visit(value) for key, value in found.items()}

    def response_call(self, node: ast.Call, name: str) -> ast.expr:
        args = self.arguments(node, name)
        tasks = args.pop("background", None)
        made = self.made_call(node, name, args)
        if tasks is None:
            return made
        self.scheduled.used = self.scheduled.after = True
        return called("$background", [made, tasks], node)

    def made_call(self, node: ast.Call, name: str, args: dict[str, ast.expr]) -> ast.expr:
        first = RESPONSE_PARAMS[name][0]
        if first not in args and name in ("JSONResponse", "RedirectResponse", "StreamingResponse", "FileResponse"):
            raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` needs `{first}`")
        usual = {
            first: placed(ast.Constant(None), node),
            "status_code": placed(ast.Constant(DEFAULT_STATUS.get(name, 200)), node),
            "media_type": placed(ast.Constant(MEDIA.get(name)), node),
            "headers": placed(ast.Constant(None), node),
        }
        parts = args | {key: value for key, value in usual.items() if key not in args}
        if name == "StreamingResponse":
            return self.streamed(parts[first], [parts[key] for key in ("status_code", "media_type", "headers")], node)
        if name == "FileResponse":
            return self.file_response(parts, node)
        if name == "RedirectResponse":
            parts["url"] = intrinsic_call("quote_text", [parts["url"]], node)
            del parts["media_type"]
            return called("$redirect_response", [], node, **parts)
        if name == "JSONResponse":
            orjson = (self.unit.imports.web_path(node.func) or "").endswith(".ORJSONResponse")
            content = parts[first]
            parts[first] = JsonText(None, True).text(content) if orjson else self.json_text(content)
        parts[first] = encoded(parts[first])
        return called("$made_response", [], node, **{"body" if key == first else key: e for key, e in parts.items()})

    def streamed(self, content: ast.expr, rest: list[ast.expr], node: ast.Call) -> ast.expr:
        self.needs.add("stream")
        return collected(content, rest, makes_async(content, self.unit, self.stack), node)

    def file_response(self, parts: dict[str, ast.expr], node: ast.Call) -> ast.expr:
        if self.current not in self.routes:
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                "`FileResponse` reads the Range header of its request, so write it in the route function",
            )
        self.needs.add("files")
        given = {"disposition" if key == "content_disposition_type" else key: e for key, e in parts.items()}
        usual = {"filename": placed(ast.Constant(None), node), "disposition": placed(ast.Constant("attachment"), node)}
        given |= {key: value for key, value in usual.items() if key not in given}
        return called("$file_response", [loaded(REQUEST, node)], node, **given)


def encoded(content: ast.expr) -> ast.expr:
    if isinstance(content, ast.Constant):
        value = content.value
        data = value.encode() if isinstance(value, str) else b"" if value is None else value
        return placed(ast.Constant(data), content)
    return intrinsic_call("encoded", [content], content)


def functions_of(node: ast.stmt) -> list[tuple[Function, bool]]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return [(node, False)]
    if isinstance(node, ast.ClassDef):
        return [(m, True) for m in node.body if isinstance(m, ast.FunctionDef | ast.AsyncFunctionDef)]
    return []


def rewrite_changed(function: Function, unit: Unit) -> None:
    for arg in fixed_parameters(function.args):
        ann = arg.annotation
        if ann is not None and mode_of(ann) is None and unit.imports.web_name(ann) in CHANGED:
            arg.annotation = subscripted("inout", ann)


def raises_starlette(program: WebProgram) -> bool:
    named = [call.func for stmt in program.body for call in calls_within(stmt)]
    named += [base for n in nodes_in(program.body) if isinstance(n, ast.ClassDef) for base in n.bases]
    return any(program.unit.imports.web_name(e) == "StarletteHTTPException" for e in named)


def unset_responses(params: list[RouteParam], dependencies: list[Dependency]) -> set[int]:
    found = {id(p.info.node) for p in params if p.kind is ParamKind.RESPONSE}
    for dep in [*dependencies, *(p.depends for p in params if p.depends is not None)]:
        found |= unset_responses(dep.params, [] if dep.override is None else [dep.override])
    return found


def rewrite_program(program: WebProgram, errors: Diagnostics) -> None:
    names = Names(program.unit, program.route_functions, program.needs, named_methods(program.body), errors)
    names.urls = Urls(program.urls, program.app.variable, names.own, program.needs)
    names.scheduled = program.scheduled
    refused = {d.message for d in errors.found} & {NEVER_SERVED, SERVED_ONLY}
    names.refused_start = program.server.commanded or bool(refused)
    names.starlette = raises_starlette(program)
    for route in (r for app in program.apps for r in app.routes):
        names.unset |= unset_responses(route.params, route.dependencies)
    names.literals.apps = {app.variable: app for app in program.apps}
    for node in program.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == program.app.lifespan:
            node.args.args = []
        with errors.within():
            for function, receiver in functions_of(node):
                rewrite_signature(function, program.unit, receiver)
                program.scheduled.lower(function)
                rewrite_changed(function, program.unit)
            names.visit(node)
    program.server.files = "files" in program.needs
