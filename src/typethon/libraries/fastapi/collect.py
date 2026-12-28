import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only, restore, span_of
from typethon.libraries.fastapi.classify import Classifier, path_names_of, route_dependency
from typethon.libraries.fastapi.frontend import Frontends
from typethon.libraries.fastapi.generators import streaming_of
from typethon.libraries.fastapi.ids import evaluated_id
from typethon.libraries.fastapi.json import LIBRARY, response_style, without_unused_orjson
from typethon.libraries.fastapi.lifespan import lifespan_dependencies
from typethon.libraries.fastapi.lower import lower_program
from typethon.libraries.fastapi.names import CANONICAL, SHOWN
from typethon.libraries.fastapi.options import (
    APP_ADVICE,
    DOCS_OPTIONS,
    GUARD_ADVICE,
    SERVED_ONLY,
    app_by_name,
    body_limit,
    docs_options,
    file_returns,
    form_limits,
    refuse_options,
    runtime_slots,
    served_from,
    url_text,
)
from typethon.libraries.fastapi.params import (
    Function,
    Literals,
    Unit,
    callee_of,
    expand_aliases,
    field_type,
    flag,
    keywords,
    table_of,
    text_option,
    texts_in,
    unit_of,
)
from typethon.libraries.fastapi.program import WebProgram
from typethon.libraries.fastapi.rewrite import DEFAULT_STATUS, MEDIA, rewrite_program
from typethon.libraries.fastapi.routes import (
    ROUTE_METHODS,
    Declared,
    Pending,
    Responding,
    Router,
    Settings,
    attach,
    check_kinds,
    combine,
    drop_registrations,
    either_fix,
    reject_unknown,
)
from typethon.libraries.fastapi.security import declare_security
from typethon.libraries.fastapi.startup_options import StartupOptions
from typethon.libraries.fastapi.state import lower_state
from typethon.libraries.fastapi.tasks import Scheduled
from typethon.libraries.fastapi.web_model import (
    RUNTIME_KEYS,
    STAND_IN,
    TEXT_SCHEMA,
    URL_KEYS,
    EnumTag,
    ModelFlags,
    Route,
    RouteSpec,
    Streaming,
    UrlRoute,
    WebApp,
    WebServer,
)
from typethon.libraries.pydantic.fields import text_keyed
from typethon.middle.library import Libraries
from typethon.middle.types import JSONV, Type
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import method_call, sole_argument
from typethon.syntax.expressions import int_literal, is_none, named, owner_read
from typethon.syntax.names import loaded_names
from typethon.syntax.new_nodes import loaded, recalled
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import assigned_call, assigned_target, called_statement
from typethon.syntax.walk import walk
from typethon.validate.annotation_names import validate_annotation_order
from typethon.validate.entry_guard import is_main_guard

SETTINGS = (
    "tags",
    "dependencies",
    "responses",
    "deprecated",
    "include_in_schema",
    "generate_unique_id_function",
    "max_body_size",
    "form_limits",
)
ROUTE_OPTIONS = (
    *SETTINGS,
    "response_model",
    "status_code",
    "summary",
    "description",
    "response_description",
    "operation_id",
    "response_model_exclude_unset",
    "response_model_exclude_defaults",
    "response_model_exclude_none",
    "response_model_by_alias",
    "response_model_include",
    "response_model_exclude",
    "response_class",
    "name",
    "methods",
    "callbacks",
    "openapi_extra",
)
INCLUDE_OPTIONS = ("prefix", *SETTINGS, "default_response_class")
ROUTER_OPTIONS = (*INCLUDE_OPTIONS, "strict_content_type")
APP_OPTIONS = (
    "title",
    "summary",
    "description",
    "version",
    "openapi_url",
    "docs_url",
    "redoc_url",
    "lifespan",
    "root_path",
    "root_path_in_servers",
    "middleware",
    "exception_handlers",
    *DOCS_OPTIONS,
)
SOCKET_OPTIONS = ("name", "dependencies")
SOCKET_ERRORS = ("WebSocketException", "WebSocketRequestValidationError", "WebSocketDisconnect")
INFO_OPTIONS = {
    "terms_of_service": "termsOfService",
    "contact": "contact",
    "license_info": "license",
    "openapi_tags": "tags",
    "servers": "servers",
    "openapi_external_docs": "externalDocs",
}
APP_SETTINGS = (
    "dependencies",
    "responses",
    "generate_unique_id_function",
    "default_response_class",
    "strict_content_type",
    "max_body_size",
    "form_limits",
)
SERVE_OPTIONS = ("host", "port", "log_level", "access_log")
LATE_OPTIONS = ("host", "port")
IDLE = {"reload": (False,), "workers": (None, 1)}
NO_RELOAD = "a compiled server cannot load a changed file again, so `uvicorn.run` takes no `reload` here"
RELOAD_ADVICE = help_only("take `reload` out, and run `typethon serve FILE --reload` while you write the program")
APP_IN_FUNCTION = (
    "the routes of an app are read when the program is compiled, so the app is a variable at the top level of a file"
)
TOP_ADVICE = help_only(
    "write `app = FastAPI(...)` and the lines that add its routes at the top level, in place of the function that "
    "makes it"
)
QUIET_LEVELS = ("critical", "error", "warning")
RESPONSE_CLASSES = (
    "Response",
    "JSONResponse",
    "HTMLResponse",
    "PlainTextResponse",
    "RedirectResponse",
    "StreamingResponse",
    "FileResponse",
)
BODY_CLASSES = ("JSONResponse", "HTMLResponse", "PlainTextResponse", "RedirectResponse", "Response")
UNSUPPORTED_RESPONSES = ("UJSONResponse",)
WEB_MODULES = ("fastapi", "starlette", "uvicorn")
PING_MS = 15000
PING_NAME = "fastapi.routing._PING_INTERVAL"


def is_web_import(node: ast.stmt) -> bool:
    if isinstance(node, ast.ImportFrom):
        return not node.level and (node.module or "").split(".")[0] in WEB_MODULES
    return isinstance(node, ast.Import) and any(a.name.split(".")[0] in WEB_MODULES for a in node.names)


def makes_web_object(node: ast.stmt, unit: Unit, kinds: tuple[str, ...] = ("FastAPI", "APIRouter")) -> bool:
    call = assigned_call(node)
    return call is not None and unit.imports.web_name(call.func) in kinds


class Scanner(Frontends):
    def __init__(self, unit: Unit, errors: Diagnostics, renames: dict[str, str]) -> None:
        self.unit = unit
        self.errors = errors
        self.renames = renames
        self.literals = Literals(unit)
        self.routers: dict[str, Router] = {}
        self.apps: dict[str, WebApp] = {}
        self.literals.apps = self.apps
        self.sites: dict[str, ast.Call] = {}
        self.serving: str | None = None
        self.serve: dict[str, object] = {}
        self.late: dict[str, ast.expr] = {}
        self.dropped: set[str] = set()
        self.module_state: list[ast.stmt] = []
        self.mounted: list[ast.stmt] = []
        self.frontends: set[str] = set()
        self.included: set[str] = set()
        self.needs: set[str] = set()
        self.startup = StartupOptions(unit, self.literals, self.needs)
        self.ping_ms = PING_MS

    def run(self, tree: ast.Module) -> list[ast.stmt]:
        kept: list[ast.stmt] = []
        for node in tree.body:
            consumed = is_main_guard(node) or makes_web_object(node, self.unit)
            with self.errors.within():
                consumed = self.statement(node)
            kept += self.startup.taken()
            if not consumed:
                kept.append(node)
        return [*kept, *self.mounted]

    def statement(self, node: ast.stmt) -> bool:
        if is_web_import(node):
            return True
        if isinstance(node, ast.Assign | ast.AnnAssign):
            return self.declaration(node)
        call = called_statement(node)
        if call is not None:
            return self.call_statement(call)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            self.decorated(node)
        return is_main_guard(node) and self.main_guard(node)

    def app_attribute(self, node: ast.Assign | ast.AnnAssign, target: ast.expr, value: ast.expr | None) -> bool:
        overridden = self.app_with(target, "dependency_overrides")
        if isinstance(target, ast.Subscript) and (router := self.app_with(target.value, "dependency_overrides")):
            self.override(router, node, target.slice, value)
        elif overridden is not None and isinstance(value, ast.Dict):
            for key, given in zip(value.keys, value.values, strict=True):
                self.override(overridden, node, key, given)
        elif isinstance(target, ast.Attribute) and self.app_with(target.value, "state") and value is not None:
            self.module_state.append(node)
        else:
            return False
        return True

    def app_with(self, e: ast.expr, name: str) -> Router | None:
        owner = owner_read(e, name)
        return self.routers[owner.id] if owner is not None and owner.id in self.apps else None

    def override(self, router: Router, at: ast.stmt, key: ast.expr | None, value: ast.expr | None) -> None:
        original = None if key is None else callee_of(self.unit, key)
        if original is None or value is None or callee_of(self.unit, value) is None:
            raise error_at(
                at,
                Code.INVALID_ARGUMENTS,
                "a dependency override maps a function, class or callable object of this program to another",
                help_only("write `app.dependency_overrides[original] = replacement`"),
            )
        router.overrides[original.name] = value

    def ping_interval(self, target: ast.expr, value: ast.expr | None, at: ast.stmt) -> bool:
        if self.unit.imports.qualified(target) != PING_NAME:
            return False
        seconds = None if value is None else self.literals.value(value)
        if isinstance(seconds, bool) or not isinstance(seconds, int | float) or seconds < 0:
            raise error_at(at, Code.INVALID_ARGUMENT_TYPE, "`_PING_INTERVAL` is a number of seconds, written out")
        self.ping_ms = round(seconds * 1000)
        return True

    def declaration(self, node: ast.Assign | ast.AnnAssign) -> bool:
        target, value = assigned_target(node), node.value
        if isinstance(target, ast.Attribute) and self.ping_interval(target, value, node):
            return True
        if isinstance(target, ast.Attribute | ast.Subscript) and self.app_attribute(node, target, value):
            return True
        if not isinstance(target, ast.Name) or not isinstance(value, ast.Call):
            return False
        kind = self.unit.imports.web_name(value.func)
        if kind in ("Jinja2Templates", "Jinja2"):
            raise error_at(
                value,
                Code.UNSUPPORTED_SYNTAX,
                "`Jinja2Templates` is not supported: a template is read and run when the program runs",
                help_only("answer with `HTMLResponse` and an f-string, or with JSON"),
            )
        if kind == "FastAPI":
            self.known_app(target.id, value)
        elif kind == "APIRouter":
            self.declare_router(target.id, value)
        return kind in ("FastAPI", "APIRouter")

    def settings_of(self, options: dict[str, ast.expr]) -> Settings:
        tags = self.literals.value(options["tags"]) if "tags" in options else []
        deps = options.get("dependencies")
        if deps is not None and not isinstance(deps, ast.List):
            raise error_at(
                deps, Code.INVALID_ARGUMENT_TYPE, "`dependencies` is a list written out, as `[Depends(check)]`"
            )
        texts = texts_in(tags)
        if texts is None:
            raise error_at(options["tags"], Code.INVALID_ARGUMENT_TYPE, "`tags` is a list of texts")
        unique = options.get("generate_unique_id_function")
        return Settings(
            tags=self.tag_names(options.get("tags"), texts),
            dependencies=tuple(deps.elts) if deps is not None else (),
            responses=self.responses_of(options.get("responses")),
            deprecated=flag(options, "deprecated", self.literals, False),
            include_in_schema=flag(options, "include_in_schema", self.literals, True),
            unique_id=None if unique is None else self.unique_function(unique),
            response_class=options.get("default_response_class"),
            strict_content=flag(options, "strict_content_type", self.literals, True)
            if "strict_content_type" in options
            else None,
            max_body=body_limit(options, self.literals),
            form_limits=form_limits(options, self.literals),
        )

    def tag_names(self, e: ast.expr | None, tags: list[str]) -> tuple[str, ...]:
        marks = [isinstance(n, ast.Attribute) for n in e.elts] if isinstance(e, ast.List) else [False] * len(tags)
        return tuple(EnumTag(t) if mark else t for t, mark in zip(tags, marks, strict=True))

    def unique_function(self, e: ast.expr) -> str:
        name = self.function_of(e).name
        self.dropped.add(name)
        return name

    def responses_of(self, e: ast.expr | None) -> dict[int | str, dict[str, object]]:
        if e is None:
            return {}
        shape = '`responses` maps a status code to a dict, as `{404: {"description": "Missing"}}`'
        found = table_of(e, self.literals, int | str, shape)
        return {k if isinstance(k, int) else str(k): text_keyed(e, v, shape) for k, v in found}

    def known_app(self, name: str, call: ast.Call) -> None:
        try:
            self.declare_app(name, call)
        except CompileError:
            if name not in self.apps:
                self.apps[name], self.sites[name] = WebApp(variable=name), call
                self.routers[name] = Router(app=self.apps[name])
            raise

    def declare_app(self, name: str, call: ast.Call) -> None:
        if name in self.apps:
            raise error_at(call, Code.NAME_CONFLICT, f"`{name}` is declared twice")
        options = self.call_options(call)
        refuse_options(options, "`FastAPI(...)`")
        reject_unknown(options, (*APP_OPTIONS, *APP_SETTINGS, *INFO_OPTIONS), "`FastAPI(...)`")
        app = WebApp(variable=name)
        for key in RUNTIME_KEYS:
            given = self.info_text(app, options, key)
            if given is not None:
                setattr(app, key, given)
        for key in URL_KEYS:
            if key in options:
                setattr(app, key, self.url_option(app, options[key], key))
        app.extra = {INFO_OPTIONS[k]: self.literals.value(v) for k, v in options.items() if k in INFO_OPTIONS}
        docs_options(app, options, self.literals)
        app.root_path = text_option(options, "root_path", self.literals) or ""
        app.root_path_in_servers = flag(options, "root_path_in_servers", self.literals, True)
        if app.root_path and (not app.root_path.startswith("/") or app.root_path.endswith("/")):
            raise error_at(
                options["root_path"], Code.INVALID_ARGUMENTS, "a root path starts with `/` and does not end with it"
            )
        if "lifespan" in options:
            app.lifespan = self.function_of(options["lifespan"]).name
        self.apps[name] = app
        self.sites[name] = call
        settings = self.settings_of({k: v for k, v in options.items() if k in APP_SETTINGS})
        self.routers[name] = Router(settings=settings, app=app)
        self.app_lists(self.routers[name], app, options)

    def app_lists(self, router: Router, app: WebApp, options: dict[str, ast.expr]) -> None:
        if "middleware" in options:
            app.middleware.extend(self.declared_middleware(app.variable, options["middleware"]))
        if "exception_handlers" in options:
            self.exception_table(router, options["exception_handlers"])

    def declared_middleware(self, variable: str, e: ast.expr) -> list[ast.Call]:
        if not isinstance(e, ast.List):
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                '`middleware` is a list written out, as `[Middleware(CORSMiddleware, allow_origins=["*"])]`',
            )
        return [self.middleware_call(variable, item) for item in e.elts][::-1]

    def middleware_call(self, variable: str, item: ast.expr) -> ast.Call:
        if not isinstance(item, ast.Call) or self.unit.imports.web_name(item.func) != "Middleware":
            raise error_at(item, Code.INVALID_ARGUMENTS, "an item of `middleware` is `Middleware(cls, options...)`")
        if len(item.args) != 1 or any(k.arg is None for k in item.keywords):
            raise error_at(item, Code.INVALID_ARGUMENTS, "`Middleware` takes the class, then options by name")
        func = placed(ast.Attribute(loaded(variable, item), "add_middleware", ast.Load()), item)
        return self.startup.settled(recalled(func, item))

    def exception_table(self, router: Router, e: ast.expr) -> None:
        if not isinstance(e, ast.Dict) or None in e.keys:
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                "`exception_handlers` is a dict written out, as `{404: not_found, MyError: on_error}`",
            )
        for key, value in zip(e.keys, e.values, strict=True):
            assert key is not None
            self.handle(router, key, self.function_of(value).name)

    def info_text(self, app: WebApp, options: dict[str, ast.expr], key: str) -> str | None:
        given = options.get(key)
        if given is None or self.literals.known(given):
            return text_option(options, key, self.literals)
        app.runtime[key] = given
        return ""

    def prefix_of(self, options: dict[str, ast.expr]) -> str:
        prefix = text_option(options, "prefix", self.literals) or ""
        if prefix and (not prefix.startswith("/") or prefix.endswith("/")):
            raise error_at(
                options["prefix"], Code.INVALID_ARGUMENTS, "a prefix starts with `/` and does not end with it"
            )
        return prefix

    def declare_router(self, name: str, call: ast.Call) -> None:
        self.routers[name] = Router()
        options = self.call_options(call)
        refuse_options(options, "`APIRouter(...)`")
        reject_unknown(options, ROUTER_OPTIONS, "`APIRouter(...)`")
        self.routers[name] = Router(self.prefix_of(options), self.settings_of(options))

    def call_options(self, call: ast.Call) -> dict[str, ast.expr]:
        if call.args:
            raise error_at(
                call.args[0], Code.INVALID_ARGUMENTS, f"`{source_text(call.func)}` takes its options by name"
            )
        return keywords(call)

    def url_option(self, app: WebApp, e: ast.expr, key: str) -> str | None:
        if not self.literals.known(e):
            app.runtime[key] = url_text(e)
            return ""
        value = self.literals.value(e)
        if value is None or isinstance(value, str):
            return value or None
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, "a url is a text or `None`")

    def function_of(self, e: ast.expr) -> Function:
        found = self.unit.defined(e)
        if not isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef):
            raise error_at(e, Code.UNRESOLVED_REFERENCE, f"`{source_text(e)}` is not a function of this program")
        return found

    def router_of(self, e: ast.expr) -> Router:
        if not isinstance(e, ast.Name) or e.id not in self.routers:
            raise error_at(
                e,
                Code.UNRESOLVED_REFERENCE,
                f"`{source_text(e)}` is not a `FastAPI` app or `APIRouter` of this program",
            )
        return self.routers[e.id]

    def require_app(self, router: Router, at: ast.AST) -> WebApp:
        if router.app is None:
            raise error_at(at, Code.INVALID_CALL, "only the `FastAPI` app takes this, not an `APIRouter`")
        return router.app

    def call_statement(self, call: ast.Call) -> bool:
        func = call.func
        if (
            not isinstance(func, ast.Attribute)
            or not isinstance(func.value, ast.Name)
            or func.value.id not in self.routers
        ):
            return False
        handler = getattr(self, f"method_{func.attr}", None)
        if handler is None:
            raise error_at(call, Code.UNSUPPORTED_SYNTAX, f"`{func.value.id}.{func.attr}(...)` is not supported yet")
        handler(self.routers[func.value.id], call)
        return True

    def method_include_router(self, target: Router, call: ast.Call) -> None:
        if len(call.args) != 1:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`include_router` takes the router, then options by name")
        source = self.router_of(call.args[0])
        self.included.add(source_text(call.args[0]))
        options = keywords(call)
        refuse_options(options, "`include_router(...)`")
        reject_unknown(options, INCLUDE_OPTIONS, "`include_router(...)`")
        prefix = self.prefix_of(options)
        included = self.settings_of(options)
        for p in list(source.pending):
            if not prefix + p.path:
                raise error_at(
                    call,
                    Code.INVALID_ARGUMENTS,
                    f"the prefix and the path of `{p.node.name}` are both empty, and a route needs one of them",
                    help_only("give `include_router` a `prefix`, or the route a path such as `/`"),
                )
            merged = combine(included, p.settings)
            attach(target, Pending(p.node, prefix + p.path, p.methods, p.options, merged, p.at, p.websocket))

    def method_add_api_route(self, target: Router, call: ast.Call) -> None:
        if len(call.args) != 2:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`add_api_route` takes the path and the function by position")
        declared = Declared(self.function_of(call.args[1]), call.args[0], keywords(call), call)
        declared.allowed = ("strict_content_type",)
        self.add_route(target, declared)

    def method_add_api_websocket_route(self, target: Router, call: ast.Call) -> None:
        if len(call.args) != 2:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`add_api_websocket_route` takes the path and the function")
        self.add_route(target, Declared(self.function_of(call.args[1]), call.args[0], keywords(call), call, True))

    def method_add_middleware(self, target: Router, call: ast.Call) -> None:
        self.require_app(target, call).middleware.append(self.startup.settled(call))

    def method_add_exception_handler(self, target: Router, call: ast.Call) -> None:
        if len(call.args) != 2:
            raise error_at(
                call, Code.INVALID_ARGUMENTS, "`add_exception_handler` takes the exception class and the function"
            )
        self.handle(target, call.args[0], self.function_of(call.args[1]).name)

    def on_event(self, app: WebApp, e: ast.expr, function: str) -> None:
        event = self.literals.value(e)
        if event not in ("startup", "shutdown"):
            raise error_at(e, Code.INVALID_ARGUMENTS, "an event is `startup` or `shutdown`")
        (app.startup if event == "startup" else app.shutdown).append(function)

    def method_add_event_handler(self, target: Router, call: ast.Call) -> None:
        if len(call.args) != 2:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`add_event_handler` takes the event and the function")
        self.on_event(self.require_app(target, call), call.args[0], self.function_of(call.args[1]).name)

    def status_key(self, e: ast.expr) -> int | None:
        found = int_literal(e)
        return found if found is not None else self.unit.imports.status(e)

    def typed_handler(self, function: str, exception: str) -> None:
        node = self.unit.defs.get(function)
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            return
        for arg, name in zip(node.args.args, ["WebRequest", exception], strict=False):
            if arg.annotation is None and name != "Exception":
                arg.annotation = loaded(name, arg)

    def handle(self, target: Router, exception: ast.expr, function: str) -> None:
        app = self.require_app(target, exception)
        code = self.status_key(exception)
        if code is not None:
            if code == 500:
                app.handlers["Exception"] = function
            else:
                app.statuses[code] = function
                self.typed_handler(function, "HTTPException")
            return
        name = self.unit.imports.web_name(exception) or (exception.id if isinstance(exception, ast.Name) else None)
        if name is None:
            raise error_at(exception, Code.INVALID_EXCEPT, "an exception handler is registered for an exception class")
        if name in SOCKET_ERRORS:
            raise error_at(exception, Code.UNSUPPORTED_SYNTAX, f"a handler for `{name}` is not supported yet")
        app.handlers[name] = function
        self.typed_handler(function, CANONICAL.get(name, name))

    def decorated(self, node: Function) -> None:
        kept: list[ast.expr] = []
        for decorator in node.decorator_list:
            with self.errors.within():
                if not self.decorator(node, decorator):
                    kept.append(decorator)
        node.decorator_list = kept

    def add_webhook(self, node: Function, d: ast.Call, app: Router) -> None:
        assert isinstance(d.func, ast.Attribute)
        if d.func.attr not in (*ROUTE_METHODS, "api_route"):
            raise error_at(d, Code.UNSUPPORTED_SYNTAX, f"`webhooks.{d.func.attr}(...)` is not supported yet")
        declared = self.declared(node, d, d.func.attr)
        reject_unknown(declared.options, ROUTE_OPTIONS, "a webhook")
        name = self.literals.value(declared.path)
        if not isinstance(name, str) or not name:
            raise error_at(declared.path, Code.INVALID_ARGUMENTS, "a webhook is named by a text")
        settings = self.settings_of(declared.options)
        app.webhooks.append(Pending(node, name, self.methods_of(declared), declared.options, settings, d))
        self.dropped.add(node.name)

    def decorator(self, node: Function, d: ast.expr) -> bool:
        found = method_call(d)
        if found is None:
            return False
        call, func = found
        described = self.app_with(func.value, "webhooks")
        if described is not None:
            self.add_webhook(node, call, described)
            return True
        router = self.known_router(func.value)
        return router is not None and self.router_decorator(router, node, call, func.attr)

    def known_router(self, e: ast.expr) -> Router | None:
        return self.routers.get(e.id) if isinstance(e, ast.Name) else None

    def router_decorator(self, router: Router, node: Function, d: ast.Call, attr: str) -> bool:
        if attr in ROUTE_METHODS or attr in ("api_route", "websocket"):
            self.add_route(router, self.declared(node, d, attr))
        elif attr == "exception_handler" and len(d.args) == 1:
            self.handle(router, d.args[0], node.name)
        elif attr == "on_event" and len(d.args) == 1:
            self.on_event(self.require_app(router, d), d.args[0], node.name)
        elif attr == "middleware":
            self.http_middleware(router, d, node)
        else:
            raise error_at(d, Code.UNSUPPORTED_SYNTAX, f"`@{source_text(d.func)}(...)` is not supported yet")
        return True

    def http_middleware(self, router: Router, d: ast.Call, node: Function) -> None:
        kind = self.literals.value(d.args[0]) if len(d.args) == 1 and not d.keywords else None
        if kind != "http":
            raise error_at(d, Code.INVALID_ARGUMENTS, '`@app.middleware("http")` is the only kind of middleware')
        self.require_app(router, d).middleware.append(placed(ast.Call(d, [ast.Name(node.name, ast.Load())], []), d))

    def declared(self, node: Function, d: ast.Call, attr: str) -> Declared:
        options = keywords(d)
        path = d.args[0] if d.args else options.pop("path", None)
        if path is None:
            raise error_at(d, Code.INVALID_ARGUMENTS, f"`{attr}` takes the path of the route")
        if attr == "websocket":
            return Declared(node, path, options, d, True)
        if attr != "api_route":
            options["methods"] = placed(ast.List([placed(ast.Constant(attr.upper()), d)], ast.Load()), d)
        return Declared(node, path, options, d)

    def methods_of(self, d: Declared) -> tuple[str, ...]:
        methods = self.literals.value(d.options["methods"]) if "methods" in d.options else ["GET"]
        if not isinstance(methods, list) or not methods or not all(isinstance(m, str) for m in methods):
            raise error_at(d.at, Code.INVALID_ARGUMENTS, "`methods` is a list of HTTP method names")
        return tuple(sorted({str(m).upper() for m in methods}))

    def add_route(self, router: Router, d: Declared) -> None:
        refuse_options(d.options, "a route")
        reject_unknown(d.options, SOCKET_OPTIONS if d.websocket else (*ROUTE_OPTIONS, *d.allowed), "a route")
        template = self.literals.value(d.path)
        if not isinstance(template, str) or (template and not template.startswith(("/", "{$"))):
            raise error_at(d.path, Code.INVALID_ARGUMENTS, "the path of a route is a text that starts with `/`")
        methods = () if d.websocket else self.methods_of(d)
        attach(router, Pending(d.node, template, methods, d.options, self.settings_of(d.options), d.at, d.websocket))

    def main_guard(self, node: ast.If) -> bool:
        steps, through = served_from(node.body, self.unit, self.errors.gone)
        self.dropped |= through
        local = {a.arg for name in through for a in own_parameters(self.unit.function(name).args)}
        for statement in steps:
            call = called_statement(statement)
            if call is not None and len(steps) == 1 and named(call.func, self.errors.gone):
                return True
            if call is None or self.unit.imports.qualified(call.func) != "uvicorn.run":
                raise error_at(statement, Code.INVALID_ENTRY_POINT, SERVED_ONLY, GUARD_ADVICE)
            self.serve_options(call, local)
        return True

    def apps_beside(self, call: ast.Call) -> set[str]:
        file = span_of(call).file
        return {self.renames.get(name, name) for name, site in self.sites.items() if span_of(site).file == file}

    def serve_options(self, call: ast.Call, local: set[str]) -> None:
        given = keywords(call)
        options = {k: v for k, v in given.items() if not (isinstance(v, ast.Constant) and v.value in IDLE.get(k, ()))}
        if "reload" in options:
            raise error_at(options["reload"], Code.UNSUPPORTED_SYNTAX, NO_RELOAD, RELOAD_ADVICE)
        reject_unknown(options, SERVE_OPTIONS, "`uvicorn.run(...)`")
        first = sole_argument(call, alone=False)
        if not isinstance(first, ast.Name) or first.id not in self.apps:
            fix = app_by_name(call, self.errors.top_at(call), self.apps_beside(call)) or APP_ADVICE
            raise error_at(call, Code.INVALID_ARGUMENTS, "`uvicorn.run` takes the `FastAPI` app of this program", fix)
        self.serving = first.id
        kinds = {"host": str, "port": int, "log_level": str, "access_log": bool}
        for key, value in options.items():
            if key in LATE_OPTIONS and not self.literals.known(value) and not loaded_names(value) & local:
                self.late[key] = value
                continue
            self.serve[key] = self.literals.value(value)
            if type(self.serve[key]) is not kinds[key]:
                raise error_at(value, Code.INVALID_ARGUMENT_TYPE, f"`{key}` is a literal {kinds[key].__name__}")

    def status_of(self, e: ast.expr | None, response_class: str) -> int:
        if e is None:
            return DEFAULT_STATUS.get(response_class, 200)
        value = self.literals.value(e)
        if isinstance(value, bool) or not isinstance(value, int) or not 100 <= value <= 599:
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                "`status_code` is a number from 100 to 599 or a `status.HTTP_...` constant",
            )
        return value

    def response_class(self, e: ast.expr | None) -> str:
        if e is None or response_style(self.unit, e) is not None:
            return "JSONResponse"
        name = self.unit.imports.web_name(e)
        if name == "FileResponse":
            return "Response"
        if name not in BODY_CLASSES:
            accepted = ", ".join(f"`{n}`" for n in (*BODY_CLASSES, "FileResponse", *LIBRARY))
            raise error_at(
                e,
                Code.UNSUPPORTED_SYNTAX,
                f"on a route that returns, `response_class` is {accepted} or a class whose `render` returns "
                "`orjson.dumps(...)`; on one that yields, `StreamingResponse` or `EventSourceResponse`",
            )
        assert name is not None
        return name

    def returned_response(self, p: Pending, disabled: bool) -> bool:
        returns = p.node.returns
        if returns is None:
            return False
        names = {self.unit.imports.web_name(n) for n in walk(returns) if isinstance(n, ast.Name | ast.Attribute)}
        if names & {*UNSUPPORTED_RESPONSES}:
            raise error_at(returns, Code.UNSUPPORTED_SYNTAX, f"`{source_text(returns)}` is not supported yet")
        found = names & {*RESPONSE_CLASSES}
        if found and self.unit.imports.web_name(returns) is None:
            if disabled:
                return False
            raise error_at(
                returns,
                Code.UNSUPPORTED_SYNTAX,
                "a route returns a `Response` alone or a value, not either: FastAPI cannot make a response model "
                "of this annotation",
                either_fix(p),
            )
        return bool(found)

    def field_names(self, e: ast.expr | None) -> tuple[str, ...] | None:
        if e is None:
            return None
        value = self.literals.value(e)
        if not isinstance(value, list | tuple | set) or not all(isinstance(v, str) for v in value):
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, 'the fields are a set of names, as `{"name", "price"}`')
        return tuple(sorted(str(v) for v in value))

    def model_flags(self, options: dict[str, ast.expr]) -> ModelFlags:
        return ModelFlags(
            flag(options, "response_model_exclude_unset", self.literals, False),
            flag(options, "response_model_exclude_defaults", self.literals, False),
            flag(options, "response_model_exclude_none", self.literals, False),
            flag(options, "response_model_by_alias", self.literals, True),
            self.field_names(options.get("response_model_include")),
            self.field_names(options.get("response_model_exclude")) or (),
        )

    def streamed(self, options: dict[str, ast.expr], explicit: ast.expr | None, stream: Streaming) -> Responding:
        flags = self.model_flags(options)
        picked = options.get("response_model_include") or options.get("response_model_exclude")
        if picked is not None:
            raise error_at(picked, Code.UNSUPPORTED_SYNTAX, "a route that yields writes every field of its items")
        if isinstance(explicit, ast.Name) and self.unit.is_class(explicit.id):
            self.dropped.add(explicit.id)
        return Responding(None, False, "StreamingResponse", None, flags, False, stream)

    def responding(self, p: Pending) -> Responding:
        node, options, settings = p.node, p.options, p.settings
        explicit = options.get("response_class", settings.response_class)
        stream = streaming_of(node, explicit, "response_model" in options, self.unit)
        if stream is not None:
            return self.streamed(options, explicit, stream)
        given = options.get("response_model")
        disabled = given is not None and is_none(given)
        chosen = options.get("response_class", settings.response_class)
        if chosen is not None and self.unit.imports.web_name(chosen) == "FileResponse":
            file_returns(node, chosen)
        passthrough = self.returned_response(p, disabled)
        if passthrough and given is not None and not disabled:
            raise error_at(
                given, Code.UNSUPPORTED_SYNTAX, "a route that returns a `Response` takes no `response_model`"
            )
        shown = given if given is not None else node.returns
        flags = self.model_flags(options)
        plain = passthrough or disabled
        returns = None if plain or shown is None else field_type(shown, self.unit)
        return Responding(
            returns,
            passthrough,
            self.response_class(chosen),
            None if plain else shown,
            flags,
            disabled,
            style=self.json_style(chosen),
            explicit=chosen is not None and response_style(self.unit, chosen) is None,
        )

    def json_style(self, e: ast.expr | None) -> int:
        style = None if e is None else response_style(self.unit, e)
        if style is not None and isinstance(e, ast.Name) and self.unit.is_class(e.id):
            self.dropped.add(e.id)
        return style or 0

    def literal_dict(self, e: ast.expr | None) -> dict[str, object]:
        if e is None:
            return {}
        return text_keyed(e, self.literals.value(e), "`openapi_extra` is a dict with text keys")

    def callbacks_of(self, e: ast.expr | None, app: WebApp) -> list[Route]:
        if e is None:
            return []
        if not isinstance(e, ast.Attribute) or e.attr != "routes":
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, "`callbacks` is `router.routes` of an `APIRouter`")
        router = self.router_of(e.value)
        self.dropped.update(p.node.name for p in router.pending)
        return [self.materialize(p, app).route for p in router.pending]

    def route_name(self, p: Pending) -> str:
        return text_option(p.options, "name", self.literals) or restore(p.node.name, self.renames)

    def bare_route(self, p: Pending, app: WebApp) -> Route:
        names, overrides = path_names_of(p.path), self.routers[app.variable].overrides
        return Route(
            path=p.path,
            methods=p.methods,
            func=p.node.name,
            name=self.route_name(p),
            params=Classifier(self.unit, names, overrides).params(p.node),
            returns=None,
            node=p.node,
            is_async=isinstance(p.node, ast.AsyncFunctionDef),
            dependencies=[route_dependency(e, self.unit, names, overrides) for e in p.settings.dependencies],
            websocket=p.websocket,
        )

    def materialize_socket(self, p: Pending, app: WebApp) -> RouteSpec:
        if not isinstance(p.node, ast.AsyncFunctionDef):
            raise error_at(p.node, Code.INVALID_ASYNC, "a websocket route is an `async def`, as FastAPI awaits it")
        route = replace(self.bare_route(p, app), include_in_schema=False, media_type=None)
        check_kinds(route)
        return RouteSpec(route, False, "", None, ModelFlags(), app=app.index)

    def materialize(self, p: Pending, app: WebApp) -> RouteSpec:
        if p.websocket:
            return self.materialize_socket(p, app)
        out = self.responding(p)
        route = replace(
            self.bare_route(p, app),
            returns=out.returns,
            response_model=p.options.get("response_model"),
            status_code=self.status_of(p.options.get("status_code"), out.response_class),
            tags=p.settings.tags,
            summary=text_option(p.options, "summary", self.literals),
            description=text_option(p.options, "description", self.literals) or self.docstring(p.node),
            response_description=text_option(p.options, "response_description", self.literals) or "Successful Response",
            operation_id=text_option(p.options, "operation_id", self.literals),
            deprecated=p.settings.deprecated,
            include_in_schema=p.settings.include_in_schema,
            responses=p.settings.responses,
            media_type=MEDIA[out.response_class] if out.stream is None else out.stream.media,
            text_schema=bool(out.style & TEXT_SCHEMA),
            stream=None if out.stream is None else out.stream.kind,
            stream_item=self.stream_item(out.stream),
            openapi_extra=self.literal_dict(p.options.get("openapi_extra")),
            callbacks=self.callbacks_of(p.options.get("callbacks"), app),
            strict_content=p.settings.strict_content is not False,
            max_body=p.settings.max_body,
            form_limits=tuple(p.settings.form_limits.items()),
            low=self.low_priority(p),
        )
        route.unique_id = route.operation_id or self.generated_id(p, route)
        check_kinds(route)
        return RouteSpec(
            route,
            out.passthrough,
            out.response_class,
            out.model,
            out.flags,
            out.unmodeled,
            out.explicit,
            app.index,
            out.stream,
            out.style,
        )

    def stream_item(self, stream: Streaming | None) -> Type | None:
        if stream is None or not stream.typed:
            return None
        return JSONV if stream.item is None else field_type(stream.item, self.unit)

    def generated_id(self, p: Pending, route: Route) -> str | None:
        if p.settings.unique_id is None:
            return None
        return evaluated_id(self.unit.function(p.settings.unique_id), route)

    def stand_in(self) -> None:
        app = WebApp(variable=STAND_IN)
        router = Router(app=app)
        for name, given in self.routers.items():
            for p in given.pending if name not in self.included else ():
                attach(router, p)
        self.apps[STAND_IN], self.routers[STAND_IN] = app, router

    def docstring(self, node: Function) -> str | None:
        text = ast.get_docstring(node)
        return text.split("\f")[0] if text else None

    def program(self, kept: list[ast.stmt]) -> WebProgram:
        apps = self.mounted_apps()
        specs: list[RouteSpec] = []
        with self.errors.within():
            runtime_slots(apps)
        for index, app in enumerate(apps):
            app.index, app.first = index, len(specs)
            router = self.routers[app.variable]
            for p in router.pending:
                if not p.path:
                    continue
                with self.errors.within():
                    specs.append(self.materialize(p, app))
            app.routes = [s.route for s in specs[app.first :]]
            for p in router.webhooks:
                with self.errors.within():
                    app.webhooks.append(self.materialize(p, app).route)
        kept = [n for n in kept if not (isinstance(n, Function | ast.ClassDef) and n.name in self.dropped)]
        kept = without_unused_orjson(kept)
        given = self.serve
        server = WebServer(
            apps[0],
            specs,
            None if "host" in self.late else str(given.get("host", "127.0.0.1")),
            -1 if "port" in self.late else int(str(given.get("port", 8000))),
            given.get("log_level", "info") not in QUIET_LEVELS,
            given.get("access_log", True) is True,
            apps=apps,
            ping_ms=self.ping_ms,
            late=self.late,
        )
        lowered = WebProgram(server, self.unit, kept, Scheduled(self.unit), module_state=self.module_state)
        lowered.needs = self.needs
        with self.errors.within():
            lowered.life = lifespan_dependencies(specs)
        lowered.urls = {
            variable: [UrlRoute(self.route_name(p), p.path, p.websocket) for p in router.pending if p.path]
            for variable, router in self.routers.items()
        }
        return lowered


def made_apps(tree: ast.Module, unit: Unit) -> list[ast.Call]:
    return [n for n in walk(tree) if isinstance(n, ast.Call) and unit.imports.web_name(n.func) == "FastAPI"]


def misses_app(errors: Diagnostics) -> bool:
    return any(d.message == APP_IN_FUNCTION for d in errors.found)


def collect_web(
    tree: ast.Module, errors: Diagnostics, libraries: Libraries, renames: dict[str, str] | None = None
) -> WebServer | None:
    unit = unit_of(tree)
    unit.libraries = libraries
    made = made_apps(tree, unit)
    if not made and not misses_app(errors):
        return None
    if made and not any(makes_web_object(node, unit, ("FastAPI",)) for node in tree.body):
        for call in made:
            errors.record(error_at(call, Code.INVALID_ENTRY_POINT, APP_IN_FUNCTION, TOP_ADVICE))
        errors.settle(tree)
    errors.woven = True
    declare_security(tree, unit)
    if "annotations" not in unit.imports.names:
        validate_annotation_order(tree, errors)
    expand_aliases(tree, unit)
    scanner = Scanner(unit, errors, renames or {})
    kept = scanner.run(tree)
    errors.drop_failed()
    if not scanner.apps:
        scanner.stand_in()
        for function in [n for node in kept for n in walk(node) if isinstance(n, Function)]:
            drop_registrations(function)
        errors.woven = any(scanner.routers[name].pending for name in scanner.apps)
    program = scanner.program(kept)
    errors.drop_failed()
    with errors.within():
        lower_state(program)
    errors.drop_failed()
    errors.shown.update(SHOWN | scanner.startup.names)
    errors.homes.update(dict.fromkeys(SHOWN.values(), "fastapi"))
    rewrite_program(program, errors)
    tree.body = lower_program(program, errors)
    errors.drop_failed()
    return program.server
