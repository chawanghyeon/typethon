import ast
import re
from dataclasses import dataclass, field
from enum import Enum

from typethon.libraries.json.crossing import ModelField
from typethon.libraries.json.dump_specs import DumpSpec
from typethon.libraries.pydantic.json_schema import Definitions
from typethon.middle.types import Type

ORJSON = 1
UJSON = 2
INDENT = 4
SORT = 8
NEWLINE = 16
NON_STR = 32
TEXT_SCHEMA = 64
RUNTIME = 31
FORM_LIMIT_KEYS = ("max_fields", "max_files", "max_part_size")
RUNTIME_KEYS = ("title", "summary", "description", "version")
URL_KEYS = ("openapi_url", "docs_url", "redoc_url")
RUNTIME_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
RAW_MARK = "\x03"
JSON_MARK = "\x04"
STAND_IN = "$app"


def runtime_marker(slot: int) -> str:
    return RAW_MARK + RUNTIME_DIGITS[slot]


def path_format(path: str) -> str:
    return re.sub(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(?::[a-zA-Z_][a-zA-Z0-9_]*)?\}", r"{\1}", path)


class EnumTag(str):
    pass


class ParamKind(Enum):
    PATH = "path"
    QUERY = "query"
    HEADER = "header"
    COOKIE = "cookie"
    BODY = "body"
    FORM = "form"
    FILE = "file"
    REQUEST = "request"
    RESPONSE = "response"
    BACKGROUND = "background"
    SCOPES = "scopes"
    WEBSOCKET = "websocket"
    DEPENDS = "depends"


@dataclass(frozen=True)
class SecurityScheme:
    name: str
    definition: dict[str, object]


@dataclass(frozen=True)
class Security:
    scheme: SecurityScheme | None = None
    scopes: tuple[str, ...] = ()


@dataclass
class Dependency:
    func: str
    params: list["RouteParam"]
    is_async: bool = False
    yields: bool = False
    use_cache: bool = True
    call: str | None = None
    returns: str | None = None
    override: "Dependency | None" = None
    security: Security | None = None
    lifespan: bool = False
    scope: str = ""


@dataclass
class RouteParam:
    name: str
    kind: ParamKind
    info: ModelField
    embed: bool = False
    depends: Dependency | None = None
    scopes: tuple[str, ...] = ()


@dataclass
class Route:
    path: str
    methods: tuple[str, ...]
    func: str
    name: str
    params: list[RouteParam]
    returns: Type | None
    node: ast.AST
    is_async: bool = False
    status_code: int = 200
    tags: tuple[str, ...] = ()
    summary: str | None = None
    description: str | None = None
    response_description: str = "Successful Response"
    operation_id: str | None = None
    deprecated: bool = False
    include_in_schema: bool = True
    dependencies: list[Dependency] = field(default_factory=list)
    responses: dict[int | str, dict[str, object]] = field(default_factory=dict)
    media_type: str | None = "application/json"
    text_schema: bool = False
    response_model: ast.expr | None = None
    unique_id: str | None = None
    openapi_extra: dict[str, object] = field(default_factory=dict)
    callbacks: list["Route"] = field(default_factory=list)
    websocket: bool = False
    strict_content: bool = True
    max_body: int | None = None
    form_limits: tuple[tuple[str, int], ...] = ()
    low: int = 0
    stream: str | None = None
    stream_item: Type | None = None

    @property
    def request(self) -> str | None:
        return next((p.name for p in self.params if p.kind is ParamKind.REQUEST), None)


@dataclass(eq=False)
class WebApp:
    variable: str
    title: str = "FastAPI"
    version: str = "0.1.0"
    summary: str | None = None
    description: str = ""
    openapi_url: str | None = "/openapi.json"
    docs_url: str | None = "/docs"
    redoc_url: str | None = "/redoc"
    routes: list[Route] = field(default_factory=list)
    webhooks: list[Route] = field(default_factory=list)
    named: Definitions = field(default_factory=Definitions)
    handlers: dict[str, str] = field(default_factory=dict)
    statuses: dict[int, str] = field(default_factory=dict)
    middleware: list[ast.Call] = field(default_factory=list)
    lifespan: str | None = None
    startup: list[str] = field(default_factory=list)
    shutdown: list[str] = field(default_factory=list)
    extra: dict[str, object] = field(default_factory=dict)
    root_path: str = ""
    root_path_in_servers: bool = True
    index: int = 0
    first: int = 0
    mounts: list["Mount"] = field(default_factory=list)
    runtime: dict[str, ast.expr] = field(default_factory=dict)
    slots: dict[str, int] = field(default_factory=dict)
    swagger_parameters: dict[str, object] = field(default_factory=dict)
    swagger_oauth: dict[str, object] | None = None
    oauth2_redirect: str | None = "/docs/oauth2-redirect"
    separate_schemas: bool = True


@dataclass(eq=False)
class Mount:
    path: str
    app: WebApp
    before: int
    at: ast.AST


@dataclass(frozen=True)
class UrlRoute:
    name: str
    path: str
    websocket: bool


@dataclass
class ModelFlags:
    exclude_unset: bool = False
    exclude_defaults: bool = False
    exclude_none: bool = False
    by_alias: bool = True
    fields: DumpSpec | None = None

    @property
    def plain(self) -> bool:
        return self == ModelFlags()

    @property
    def bits(self) -> int:
        given = (not self.by_alias, self.exclude_none, self.exclude_defaults, self.exclude_unset)
        return sum(1 << i for i, on in enumerate(given) if on)


@dataclass(frozen=True)
class Streaming:
    kind: str
    media: str | None
    item: ast.expr | None = None
    typed: bool = False


@dataclass
class RouteSpec:
    route: Route
    passthrough: bool
    response_class: str
    model: ast.expr | None
    flags: ModelFlags
    unmodeled: bool = False
    explicit: bool = False
    app: int = 0
    stream: Streaming | None = None
    style: int = 0
    reads: bool = False
    python: bool = False


@dataclass
class Read:
    param: RouteParam
    embed: bool


@dataclass
class WebServer:
    app: WebApp
    specs: list[RouteSpec]
    host: str | None = "127.0.0.1"
    port: int = 8000
    info: bool = True
    access: bool = True
    reads: list[Read] = field(default_factory=list)
    request_state: bool = False
    files: bool = False
    apps: list[WebApp] = field(default_factory=list)
    ping_ms: int = 15000
    raw_bodies: bool = False
    late: dict[str, ast.expr] = field(default_factory=dict)
    commanded: bool = False
