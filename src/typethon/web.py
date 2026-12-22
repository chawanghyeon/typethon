import ast
import re
from collections.abc import Collection
from dataclasses import dataclass, field

from typethon.astutil import assigned_target, called_statement, is_none, method_call, placed, source_text
from typethon.codes import Code
from typethon.errors import Diagnostics, error_at, help_only
from typethon.model_fields import text_keyed
from typethon.natives import built
from typethon.syntax import validate_annotation_order
from typethon.types import Type
from typethon.web_ids import evaluated_id
from typethon.web_lower import WebProgram, lower_program
from typethon.web_model import EnumTag, ModelFlags, Mount, Route, RouteSpec, WebApp, WebServer
from typethon.web_params import (
    Classifier,
    Function,
    Literals,
    Unit,
    callee_of,
    expand_aliases,
    field_type,
    flag,
    keywords,
    path_names_of,
    route_dependency,
    table_of,
    text_option,
    texts_in,
    unit_of,
)
from typethon.web_rewrite import DEFAULT_STATUS, MEDIA, rewrite_program
from typethon.web_security import declare_security
from typethon.web_state import lower_state
from typethon.web_tasks import Scheduled

ROUTE_METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "trace")
SETTINGS = ("tags", "dependencies", "responses", "deprecated", "include_in_schema", "generate_unique_id_function")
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
ROUTER_OPTIONS = ("prefix", *SETTINGS, "default_response_class")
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
)
INFO_OPTIONS = {
    "terms_of_service": "termsOfService",
    "contact": "contact",
    "license_info": "license",
    "openapi_tags": "tags",
    "servers": "servers",
}
APP_SETTINGS = ("dependencies", "responses", "generate_unique_id_function", "default_response_class")
SERVE_OPTIONS = ("host", "port", "log_level", "access_log")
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
UNSUPPORTED_RESPONSES = ("ORJSONResponse", "UJSONResponse")
WEB_MODULES = ("fastapi", "starlette", "uvicorn")
MOUNT_PATH = re.compile(r"(?:[^{}]|\{[A-Za-z_][A-Za-z0-9_]*(?::(?:str|path|int|float|uuid))?\})*")
MOUNT_DEPTH = 4
MOUNT_PARAMS = 7
NESTING = f"mounts nest at most {MOUNT_DEPTH} deep, and an app is never mounted in itself or in an app it mounts"
STATIC_OPTIONS = ("directory", "html", "check_dir", "follow_symlink")
STATIC_METHODS = '["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"]'
STATIC_ALIASES = {
    "ttw_Request": "starlette.requests.Request",
    "ttw_Response": "starlette.responses.Response",
}


@dataclass
class Settings:
    tags: tuple[str, ...] = ()
    dependencies: tuple[ast.expr, ...] = ()
    responses: dict[int | str, dict[str, object]] = field(default_factory=dict)
    deprecated: bool = False
    include_in_schema: bool = True
    unique_id: str | None = None
    response_class: ast.expr | None = None


@dataclass
class Pending:
    node: Function
    path: str
    methods: tuple[str, ...]
    options: dict[str, ast.expr]
    settings: Settings
    at: ast.AST


@dataclass
class Router:
    prefix: str = ""
    settings: Settings = field(default_factory=Settings)
    pending: list[Pending] = field(default_factory=list)
    app: WebApp | None = None
    webhooks: list[Pending] = field(default_factory=list)
    overrides: dict[str, ast.expr] = field(default_factory=dict)


@dataclass
class Declared:
    node: Function
    path: ast.expr
    options: dict[str, ast.expr]
    at: ast.AST


@dataclass
class Responding:
    returns: Type | None
    passthrough: bool
    response_class: str
    model: ast.expr | None
    flags: ModelFlags
    unmodeled: bool


def combine(outer: Settings, inner: Settings) -> Settings:
    return Settings(
        tags=(*outer.tags, *inner.tags),
        dependencies=(*outer.dependencies, *inner.dependencies),
        responses={**outer.responses, **inner.responses},
        deprecated=outer.deprecated or inner.deprecated,
        include_in_schema=outer.include_in_schema and inner.include_in_schema,
        unique_id=inner.unique_id or outer.unique_id,
        response_class=outer.response_class if inner.response_class is None else inner.response_class,
    )


def attach(router: Router, route: Pending) -> None:
    settings = combine(router.settings, route.settings)
    router.pending.append(
        Pending(route.node, router.prefix + route.path, route.methods, route.options, settings, route.at)
    )


def reject_unknown(options: dict[str, ast.expr], allowed: tuple[str, ...], what: str) -> None:
    for name, value in options.items():
        if name not in allowed:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{name}=...` is not supported in {what} yet")


def is_web_import(node: ast.stmt) -> bool:
    if isinstance(node, ast.ImportFrom):
        return not node.level and (node.module or "").split(".")[0] in WEB_MODULES
    return isinstance(node, ast.Import) and any(a.name.split(".")[0] in WEB_MODULES for a in node.names)


def is_main_guard(node: ast.If) -> bool:
    test = node.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


class Scanner:
    def __init__(self, unit: Unit, errors: Diagnostics) -> None:
        self.unit = unit
        self.errors = errors
        self.literals = Literals(unit)
        self.routers: dict[str, Router] = {}
        self.apps: dict[str, WebApp] = {}
        self.sites: dict[str, ast.Call] = {}
        self.serving: str | None = None
        self.serve: dict[str, object] = {}
        self.dropped: set[str] = set()
        self.module_state: list[ast.stmt] = []
        self.mounted: list[ast.stmt] = []
        self.needs: set[str] = set()

    def run(self, tree: ast.Module) -> list[ast.stmt]:
        kept: list[ast.stmt] = []
        for node in tree.body:
            consumed = False
            with self.errors.within():
                consumed = self.statement(node)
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
        return isinstance(node, ast.If) and is_main_guard(node) and self.main_guard(node)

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
        if not isinstance(e, ast.Attribute) or e.attr != name or not isinstance(e.value, ast.Name):
            return None
        return self.routers[e.value.id] if e.value.id in self.apps else None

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

    def declaration(self, node: ast.Assign | ast.AnnAssign) -> bool:
        target, value = assigned_target(node), node.value
        if isinstance(target, ast.Attribute | ast.Subscript) and self.app_attribute(node, target, value):
            return True
        if not isinstance(target, ast.Name) or not isinstance(value, ast.Call):
            return False
        kind = self.unit.imports.web_name(value.func)
        if kind == "FastAPI":
            self.declare_app(target.id, value)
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

    def declare_app(self, name: str, call: ast.Call) -> None:
        if name in self.apps:
            raise error_at(call, Code.NAME_CONFLICT, f"`{name}` is declared twice")
        options = self.call_options(call)
        reject_unknown(options, (*APP_OPTIONS, *APP_SETTINGS, *INFO_OPTIONS), "`FastAPI(...)`")
        app = WebApp(variable=name)
        for key in ("title", "summary", "description", "version"):
            given = text_option(options, key, self.literals)
            if given is not None:
                setattr(app, key, given)
        for key in ("openapi_url", "docs_url", "redoc_url"):
            if key in options:
                setattr(app, key, self.url_option(options[key]))
        app.extra = {INFO_OPTIONS[k]: self.literals.value(v) for k, v in options.items() if k in INFO_OPTIONS}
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

    def declare_router(self, name: str, call: ast.Call) -> None:
        options = self.call_options(call)
        reject_unknown(options, ROUTER_OPTIONS, "`APIRouter(...)`")
        prefix = text_option(options, "prefix", self.literals) or ""
        if prefix and (not prefix.startswith("/") or prefix.endswith("/")):
            raise error_at(
                options["prefix"], Code.INVALID_ARGUMENTS, "a prefix starts with `/` and does not end with it"
            )
        self.routers[name] = Router(prefix, self.settings_of(options))

    def call_options(self, call: ast.Call) -> dict[str, ast.expr]:
        if call.args:
            raise error_at(
                call.args[0], Code.INVALID_ARGUMENTS, f"`{source_text(call.func)}` takes its options by name"
            )
        return keywords(call)

    def url_option(self, e: ast.expr) -> str | None:
        value = self.literals.value(e)
        if value is None or isinstance(value, str):
            return value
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
        options = keywords(call)
        reject_unknown(options, ROUTER_OPTIONS, "`include_router(...)`")
        prefix = text_option(options, "prefix", self.literals) or ""
        included = self.settings_of(options)
        for p in list(source.pending):
            attach(target, Pending(p.node, prefix + p.path, p.methods, p.options, combine(included, p.settings), p.at))

    def method_mount(self, target: Router, call: ast.Call) -> None:
        owner = self.require_app(target, call)
        names, options = ("path", "app"), keywords(call)
        reject_unknown(options, (*names, "name"), "`mount(...)`")
        found = dict(zip(names, call.args, strict=False))
        if len(call.args) > len(names) or {*found} & {*options} or not {*names} <= {*found, *options}:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`mount` takes the path and the app, then `name=` by name")
        given = found | options
        text_option(options, "name", self.literals)
        path, mounted = self.mount_path(given["path"]), given["app"]
        if isinstance(mounted, ast.Call) and self.unit.imports.web_name(mounted.func) == "StaticFiles":
            self.mount_files(target, path, mounted, call)
        else:
            owner.mounts.append(Mount(path, self.mounted_app(mounted), len(target.pending), call))

    def mount_path(self, e: ast.expr) -> str:
        path = self.literals.value(e)
        if not isinstance(path, str) or (path and not path.startswith("/")) or not MOUNT_PATH.fullmatch(path):
            raise error_at(
                e,
                Code.INVALID_ARGUMENTS,
                "the path of a mount is empty or starts with `/`, and may hold parameters as `{name}` or `{name:int}`",
            )
        names = re.findall(r"\{([^}:]+)", path)
        if len(names) != len({*names}) or "path" in names or len(names) > MOUNT_PARAMS:
            raise error_at(
                e,
                Code.INVALID_ARGUMENTS,
                f"a mount path has at most {MOUNT_PARAMS} parameters, each named once, none `path`",
            )
        return path.rstrip("/")

    def mounted_app(self, e: ast.expr) -> WebApp:
        router = self.known_router(e)
        if router is None or router.app is None:
            raise error_at(
                e,
                Code.UNRESOLVED_REFERENCE,
                f"`{source_text(e)}` is not a `FastAPI` app of this program",
                help_only("`mount` takes an app declared before it"),
            )
        return router.app

    def method_add_api_route(self, target: Router, call: ast.Call) -> None:
        if len(call.args) != 2:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`add_api_route` takes the path and the function by position")
        self.add_route(target, Declared(self.function_of(call.args[1]), call.args[0], keywords(call), call))

    def mount_files(self, router: Router, prefix: str, files: ast.Call, at: ast.Call) -> None:
        options = self.call_options(files)
        reject_unknown(options, STATIC_OPTIONS, "`StaticFiles(...)`")
        directory = text_option(options, "directory", self.literals)
        if directory is None:
            raise error_at(
                files, Code.INVALID_ARGUMENTS, '`StaticFiles` takes `directory` as a text, as `directory="static"`'
            )
        html = flag(options, "html", self.literals, False)
        follow = flag(options, "follow_symlink", self.literals, False)
        flag(options, "check_dir", self.literals, True)
        self.static_route(router, prefix, (directory, html, follow), at)

    def static_route(self, router: Router, prefix: str, given: tuple[str, bool, bool], at: ast.Call) -> None:
        name = f"ttw_static_{len(self.mounted)}"
        directory, html, follow = given
        body = f"return ttw__static_response(request, {directory!r}, static_path, {html}, {follow})"
        head = f"async def {name}(static_path: str, request: ttw_Request) -> ttw_Response:"
        [node] = built(f"{head}\n    {body}\n", at)
        assert isinstance(node, ast.AsyncFunctionDef)
        self.unit.imports.names.update(STATIC_ALIASES)
        self.unit.defs[name] = node
        self.mounted.append(node)
        self.needs.add("files")
        options = {
            "methods": ast.parse(STATIC_METHODS, mode="eval").body,
            "include_in_schema": ast.parse("False", mode="eval").body,
        }
        path = placed(ast.Constant(f"{prefix}/{{static_path:path}}"), at)
        self.add_route(router, Declared(node, path, options, at))

    def method_add_middleware(self, target: Router, call: ast.Call) -> None:
        self.require_app(target, call).middleware.append(call)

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

    def handle(self, target: Router, exception: ast.expr, function: str) -> None:
        name = self.unit.imports.web_name(exception) or (exception.id if isinstance(exception, ast.Name) else None)
        if name is None:
            raise error_at(exception, Code.INVALID_EXCEPT, "an exception handler is registered for an exception class")
        self.require_app(target, exception).handlers["HTTPException" if name == "StarletteHTTPException" else name] = (
            function
        )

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
        if attr in ROUTE_METHODS or attr == "api_route":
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
        if attr != "api_route":
            options["methods"] = placed(ast.List([placed(ast.Constant(attr.upper()), d)], ast.Load()), d)
        return Declared(node, path, options, d)

    def methods_of(self, d: Declared) -> tuple[str, ...]:
        methods = self.literals.value(d.options["methods"]) if "methods" in d.options else ["GET"]
        if not isinstance(methods, list) or not methods or not all(isinstance(m, str) for m in methods):
            raise error_at(d.at, Code.INVALID_ARGUMENTS, "`methods` is a list of HTTP method names")
        return tuple(str(m).upper() for m in methods)

    def add_route(self, router: Router, d: Declared) -> None:
        reject_unknown(d.options, ROUTE_OPTIONS, "a route")
        template = self.literals.value(d.path)
        if not isinstance(template, str) or (template and not template.startswith(("/", "{$"))):
            raise error_at(d.path, Code.INVALID_ARGUMENTS, "the path of a route is a text that starts with `/`")
        attach(router, Pending(d.node, template, self.methods_of(d), d.options, self.settings_of(d.options), d.at))

    def main_guard(self, node: ast.If) -> bool:
        body = node.body
        main = self.unit.defined(call.func) if (call := called_statement(body[0])) is not None else None
        if main is not None and len(body) == 1:
            body = main.body
            self.dropped.add(main.name)
        calls = [called_statement(s) for s in body]
        for call in calls:
            if call is None or self.unit.imports.qualified(call.func) != "uvicorn.run":
                raise error_at(
                    node,
                    Code.INVALID_ENTRY_POINT,
                    "the guard of a web program only calls `uvicorn.run(app)`, as nothing else runs when it is served",
                    help_only("move the rest into the `lifespan` of the app"),
                )
            self.serve_options(call)
        return True

    def serve_options(self, call: ast.Call) -> None:
        options = keywords(call)
        reject_unknown(options, SERVE_OPTIONS, "`uvicorn.run(...)`")
        first = call.args[0] if len(call.args) == 1 else None
        if not isinstance(first, ast.Name) or first.id not in self.apps:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`uvicorn.run` takes the `FastAPI` app of this program")
        self.serving = first.id
        kinds = {"host": str, "port": int, "log_level": str, "access_log": bool}
        for key, value in options.items():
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
        if e is None:
            return "JSONResponse"
        name = self.unit.imports.web_name(e)
        if name not in BODY_CLASSES:
            raise error_at(
                e,
                Code.UNSUPPORTED_SYNTAX,
                f"`response_class` is {', '.join(f'`{name}`' for name in BODY_CLASSES)} for now",
            )
        assert name is not None
        return name

    def returned_response(self, node: Function) -> bool:
        returns = node.returns
        if returns is None:
            return False
        names = {self.unit.imports.web_name(n) for n in ast.walk(returns) if isinstance(n, ast.Name | ast.Attribute)}
        if names & {*UNSUPPORTED_RESPONSES}:
            raise error_at(returns, Code.UNSUPPORTED_SYNTAX, f"`{source_text(returns)}` is not supported yet")
        found = names & {*RESPONSE_CLASSES}
        if found and self.unit.imports.web_name(returns) is None:
            raise error_at(
                returns, Code.UNSUPPORTED_SYNTAX, "a route returns a `Response` alone or a value, not either"
            )
        return bool(found)

    def field_names(self, e: ast.expr | None) -> tuple[str, ...] | None:
        if e is None:
            return None
        value = self.literals.value(e)
        if not isinstance(value, list | tuple | set) or not all(isinstance(v, str) for v in value):
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, 'the fields are a set of names, as `{"name", "price"}`')
        return tuple(sorted(str(v) for v in value))

    def responding(self, node: Function, options: dict[str, ast.expr], settings: Settings) -> Responding:
        given = options.get("response_model")
        passthrough = self.returned_response(node)
        disabled = given is not None and is_none(given)
        if passthrough and given is not None and not disabled:
            raise error_at(
                given, Code.UNSUPPORTED_SYNTAX, "a route that returns a `Response` takes no `response_model`"
            )
        shown = given if given is not None else node.returns
        flags = ModelFlags(
            flag(options, "response_model_exclude_unset", self.literals, False),
            flag(options, "response_model_exclude_defaults", self.literals, False),
            flag(options, "response_model_exclude_none", self.literals, False),
            flag(options, "response_model_by_alias", self.literals, True),
            self.field_names(options.get("response_model_include")),
            self.field_names(options.get("response_model_exclude")) or (),
        )
        plain = passthrough or disabled
        returns = None if plain or shown is None else field_type(shown, self.unit)
        return Responding(
            returns,
            passthrough,
            self.response_class(options.get("response_class", settings.response_class)),
            None if plain else shown,
            flags,
            disabled,
        )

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

    def materialize(self, p: Pending, app: WebApp) -> RouteSpec:
        names = path_names_of(p.path)
        out = self.responding(p.node, p.options, p.settings)
        route = Route(
            path=p.path,
            methods=p.methods,
            func=p.node.name,
            name=text_option(p.options, "name", self.literals) or p.node.name,
            params=Classifier(self.unit, names, self.routers[app.variable].overrides).params(p.node),
            returns=out.returns,
            node=p.node,
            response_model=p.options.get("response_model"),
            is_async=isinstance(p.node, ast.AsyncFunctionDef),
            status_code=self.status_of(p.options.get("status_code"), out.response_class),
            tags=p.settings.tags,
            summary=text_option(p.options, "summary", self.literals),
            description=text_option(p.options, "description", self.literals) or self.docstring(p.node),
            response_description=text_option(p.options, "response_description", self.literals) or "Successful Response",
            operation_id=text_option(p.options, "operation_id", self.literals),
            deprecated=p.settings.deprecated,
            include_in_schema=p.settings.include_in_schema,
            dependencies=[
                route_dependency(e, self.unit, names, self.routers[app.variable].overrides)
                for e in p.settings.dependencies
            ],
            responses=p.settings.responses,
            media_type=MEDIA[out.response_class],
            openapi_extra=self.literal_dict(p.options.get("openapi_extra")),
            callbacks=self.callbacks_of(p.options.get("callbacks"), app),
        )
        route.unique_id = route.operation_id or self.generated_id(p, route)
        return RouteSpec(
            route,
            out.passthrough,
            out.response_class,
            out.model,
            out.flags,
            out.unmodeled,
            "status_code" in p.options,
            app.index,
        )

    def generated_id(self, p: Pending, route: Route) -> str | None:
        if p.settings.unique_id is None:
            return None
        return evaluated_id(self.unit.function(p.settings.unique_id), route)

    def docstring(self, node: Function) -> str | None:
        text = ast.get_docstring(node)
        return text.split("\f")[0] if text else None

    def root_app(self) -> WebApp:
        assert self.apps
        mounted = {id(m.app) for a in self.apps.values() for m in a.mounts}
        free = [a for a in self.apps.values() if id(a) not in mounted]
        served = self.apps.get(self.serving) if self.serving is not None else None
        named = [a for a in free if a.variable == "app"]
        if served is None:
            served = free[0] if len(free) == 1 else named[0] if named else None
        if served is None and not free:
            raise error_at(next(m.at for a in self.apps.values() for m in a.mounts), Code.INVALID_ARGUMENTS, NESTING)
        if served is None:
            first, other = free[:2]
            raise error_at(
                self.sites[other.variable],
                Code.NAME_CONFLICT,
                f"`{first.variable}` and `{other.variable}` are both served, as neither is mounted in the other",
                help_only(f"mount one with `{first.variable}.mount(path, {other.variable})`"),
            )
        return served

    def walk(self, app: WebApp, above: tuple[WebApp, ...], dynamic: bool, found: list[WebApp]) -> None:
        here = (*above, app)
        if all(app is not seen for seen in found):
            found.append(app)
        for mount in app.mounts:
            inside = dynamic or "{" in mount.path
            if any(mount.app is a for a in here) or len(here) > MOUNT_DEPTH:
                raise error_at(mount.at, Code.INVALID_ARGUMENTS, NESTING)
            if inside and mount.app.root_path_in_servers and "servers" in mount.app.extra:
                raise error_at(
                    mount.at,
                    Code.INVALID_ARGUMENTS,
                    "an app mounted at a path with parameters cannot give `servers`, as its document names that path",
                    help_only("give `root_path_in_servers=False` to the mounted app, or drop `servers`"),
                )
            self.walk(mount.app, here, inside, found)

    def mounted_apps(self) -> list[WebApp]:
        root = self.root_app()
        found: list[WebApp] = []
        self.walk(root, (), False, found)
        for app in self.apps.values():
            if all(app is not seen for seen in found):
                raise error_at(
                    self.sites[app.variable],
                    Code.NAME_CONFLICT,
                    f"`{app.variable}` is not mounted in the served app `{root.variable}`",
                    help_only(f"mount it with `{root.variable}.mount(path, {app.variable})`"),
                )
            if app is not root and app.root_path:
                raise error_at(
                    self.sites[app.variable],
                    Code.UNSUPPORTED_SYNTAX,
                    "a mounted app takes no `root_path`, as the path it is mounted at is its root",
                )
            if app is not root and app.middleware:
                raise error_at(
                    app.middleware[0],
                    Code.UNSUPPORTED_SYNTAX,
                    "middleware of a mounted app is not supported yet",
                    help_only("add it to the served app"),
                )
            if app is not root and (app.lifespan is not None or app.startup or app.shutdown):
                raise error_at(
                    self.sites[app.variable],
                    Code.UNSUPPORTED_SYNTAX,
                    "a mounted app starts no `lifespan` or event handler of its own, as starlette's `Mount` runs none",
                    help_only("give them to the served app"),
                )
        return found

    def program(self, kept: list[ast.stmt]) -> WebProgram:
        apps = self.mounted_apps()
        specs: list[RouteSpec] = []
        for index, app in enumerate(apps):
            app.index, app.first = index, len(specs)
            router = self.routers[app.variable]
            for p in router.pending:
                with self.errors.within():
                    specs.append(self.materialize(p, app))
            app.routes = [s.route for s in specs[app.first :]]
            for p in router.webhooks:
                with self.errors.within():
                    app.webhooks.append(self.materialize(p, app).route)
        kept = [n for n in kept if not (isinstance(n, Function) and n.name in self.dropped)]
        given = self.serve
        server = WebServer(
            apps[0],
            specs,
            str(given.get("host", "127.0.0.1")),
            int(str(given.get("port", 8000))),
            given.get("log_level", "info") not in QUIET_LEVELS,
            given.get("access_log", True) is True,
            apps=apps,
        )
        lowered = WebProgram(server, self.unit, kept, Scheduled(self.unit), module_state=self.module_state)
        lowered.needs = self.needs
        return lowered


def finds_app(tree: ast.Module, unit: Unit) -> bool:
    return any(isinstance(n, ast.Call) and unit.imports.web_name(n.func) == "FastAPI" for n in ast.walk(tree))


def collect_web(tree: ast.Module, errors: Diagnostics, reshaped: Collection[str] = ()) -> WebServer | None:
    unit = unit_of(tree)
    if not finds_app(tree, unit):
        return None
    declare_security(tree, unit)
    if "annotations" not in unit.imports.names:
        with errors.within():
            validate_annotation_order(tree)
    expand_aliases(tree, unit)
    scanner = Scanner(unit, errors)
    kept = scanner.run(tree)
    errors.abort_if_errors()
    program = scanner.program(kept)
    program.reshaped = reshaped
    errors.abort_if_errors()
    with errors.within():
        lower_state(program)
    errors.abort_if_errors()
    rewrite_program(program, errors)
    tree.body = lower_program(program, errors)
    errors.abort_if_errors()
    return program.server
