import ast
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, written_after, written_before
from typethon.libraries.fastapi.params import Function
from typethon.libraries.fastapi.web_model import ModelFlags, ParamKind, Route, RouteParam, Streaming, WebApp
from typethon.middle.types import Type
from typethon.syntax.annotation_parts import ends_annotated, plain_type
from typethon.syntax.astutil import placed
from typethon.syntax.calls import method_call
from typethon.syntax.names import read_names
from typethon.syntax.statements import assigned_name, assigned_value, replaced_in
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import own_nodes

SOCKET_KINDS = (
    ParamKind.PATH,
    ParamKind.QUERY,
    ParamKind.HEADER,
    ParamKind.COOKIE,
    ParamKind.WEBSOCKET,
    ParamKind.DEPENDS,
)

ROUTE_METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "trace")
REGISTERING = ("api_route", "websocket", "middleware", "exception_handler", "on_event")
ROUTER_ONLY = ("strict_content_type",)


@dataclass
class Settings:
    tags: tuple[str, ...] = ()
    dependencies: tuple[ast.expr, ...] = ()
    responses: dict[int | str, dict[str, object]] = field(default_factory=dict)
    deprecated: bool = False
    include_in_schema: bool = True
    unique_id: str | None = None
    response_class: ast.expr | None = None
    strict_content: bool | None = None
    max_body: int | None = None
    form_limits: dict[str, int] = field(default_factory=dict)


@dataclass
class Pending:
    node: Function
    path: str
    methods: tuple[str, ...]
    options: dict[str, ast.expr]
    settings: Settings
    at: ast.AST
    websocket: bool = False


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
    websocket: bool = False
    allowed: tuple[str, ...] = ()


@dataclass
class Responding:
    returns: Type | None
    passthrough: bool
    response_class: str
    model: ast.expr | None
    flags: ModelFlags
    unmodeled: bool
    stream: Streaming | None = None
    style: int = 0
    explicit: bool = False


def combine(outer: Settings, inner: Settings) -> Settings:
    return Settings(
        tags=(*outer.tags, *inner.tags),
        dependencies=(*outer.dependencies, *inner.dependencies),
        responses={**outer.responses, **inner.responses},
        deprecated=outer.deprecated or inner.deprecated,
        include_in_schema=outer.include_in_schema and inner.include_in_schema,
        unique_id=inner.unique_id or outer.unique_id,
        response_class=outer.response_class if inner.response_class is None else inner.response_class,
        strict_content=outer.strict_content if inner.strict_content is None else inner.strict_content,
        max_body=outer.max_body if inner.max_body is None else inner.max_body,
        form_limits={**outer.form_limits, **inner.form_limits},
    )


def attach(router: Router, route: Pending) -> None:
    settings = combine(router.settings, route.settings)
    router.pending.append(
        Pending(
            route.node, router.prefix + route.path, route.methods, route.options, settings, route.at, route.websocket
        )
    )


def either_fix(route: Pending) -> Fix:
    call, off = route.at, "response_model=None"
    if "response_model" in route.options:
        return help_only(f"write `{off}` in place of the model to let the route return either")
    message = f"add `{off}` to the decorator to let the route return either"
    if not isinstance(call, ast.Call) or not (call.keywords or call.args):
        return help_only(message)
    named = call.keywords[0] if call.keywords else None
    edit = written_after(call.args[-1], f", {off}") if named is None else written_before(named, f"{off}, ")
    return Fix(message, Applicability.UNSAFE, (edit,))


def fits(kind: ParamKind, websocket: bool) -> bool:
    return kind in SOCKET_KINDS if websocket else kind is not ParamKind.WEBSOCKET


def misplaced(params: list[RouteParam], websocket: bool) -> RouteParam | None:
    for p in params:
        nested = misplaced(p.depends.params, websocket) if p.depends is not None else None
        found = p if not fits(p.kind, websocket) else nested
        if found is not None:
            return found
    return None


def check_kinds(route: Route) -> None:
    found = misplaced([*(q for d in route.dependencies for q in d.params), *route.params], route.websocket)
    if found is None:
        return
    where = (
        f"a {found.kind.value} parameter, which a websocket route does not have" if route.websocket else "a `WebSocket`"
    )
    tail = "" if route.websocket else ", which only a websocket route takes"
    raise error_at(found.info.node, Code.INVALID_ARGUMENTS, f"`{found.name}` is {where}{tail}")


def reject_unknown(options: dict[str, ast.expr], allowed: tuple[str, ...], what: str) -> None:
    for name, value in options.items():
        if name in ROUTER_ONLY and name not in allowed:
            raise error_at(
                value,
                Code.INVALID_ARGUMENTS,
                f"FastAPI takes `{name}` in `FastAPI(...)`, `APIRouter(...)` or `add_api_route`, not in {what}",
                help_only(f"pass `{name}=...` to the router that holds the route"),
            )
        if name not in allowed:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{name}=...` is not supported in {what} yet")


def registers(e: ast.expr) -> bool:
    call = method_call(e)
    return call is not None and call[1].attr in (*ROUTE_METHODS, *REGISTERING)


def read_aliases(function: Function) -> None:
    aliases = {name: s for s in function.body if (name := assigned_name(s)) and ends_annotated(assigned_value(s))}
    types = {name: plain_type(value) for name, s in aliases.items() if (value := assigned_value(s)) is not None}
    if types:
        function.body = replaced_in([s for s in function.body if s not in aliases.values()], Replaced(types))


def drop_registrations(function: Function) -> None:
    read_aliases(function)
    for node in own_nodes(function):
        if isinstance(node, Function):
            node.decorator_list = [d for d in node.decorator_list if not registers(d)]
    used = {name for s in function.body for name in read_names(s)}
    left = [s for s in function.body if not (isinstance(s, Function) and s.decorator_list and s.name not in used)]
    function.body = left or [placed(ast.Pass(), function)]
