import ast
import importlib.metadata
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import Enum

from typethon.middle.types import LitT, NamedT, Type, show
from typethon.syntax.annotation_parts import annotation_members, subscript_args
from typethon.syntax.astutil import is_ellipsis, is_none, named, tree_text

DEFAULT_VERSION = "2.10"
HANDLERS = (("ValueError", "Value error, ", "value_error"), ("AssertionError", "Assertion failed, ", "assertion_error"))
INFO_FIELD = "model_field_name"
INFO_HELD = "model_data_"
INFO_KNOWN = "model_has_"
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
RUNTIME_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
RAW_MARK = "\x03"
JSON_MARK = "\x04"


def runtime_slot(app_index: int, key: str) -> int:
    return app_index * len(RUNTIME_KEYS) + RUNTIME_KEYS.index(key)


def runtime_marker(app_index: int, key: str) -> str:
    return RAW_MARK + RUNTIME_DIGITS[runtime_slot(app_index, key)]


def displayed(e: ast.expr) -> str:
    members = annotation_members(e)
    if len(members) > 1:
        return f"Union[{', '.join(map(displayed, members))}]"
    if is_none(e):
        return "NoneType"
    if is_ellipsis(e):
        return "..."
    if isinstance(e, ast.Subscript) and not named(e.value, ("Literal",)):
        return f"{tree_text(e.value)}[{', '.join(map(displayed, subscript_args(e)))}]"
    return tree_text(e)


def parametrized(name: str, separator: str = ", ") -> str:
    if "[" not in name:
        return name
    try:
        e = ast.parse(name, mode="eval").body
    except SyntaxError:
        return name
    if not isinstance(e, ast.Subscript):
        return name
    return f"{tree_text(e.value)}[{separator.join(map(displayed, subscript_args(e)))}]"


def path_format(path: str) -> str:
    return re.sub(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(?::[a-zA-Z_][a-zA-Z0-9_]*)?\}", r"{\1}", path)


def pydantic_version() -> str:
    try:
        found = importlib.metadata.version("pydantic")
    except importlib.metadata.PackageNotFoundError:
        return DEFAULT_VERSION
    return ".".join(found.split(".")[:2])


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
class Constraints:
    gt: float | int | None = None
    ge: float | int | None = None
    lt: float | int | None = None
    le: float | int | None = None
    multiple_of: float | int | None = None
    min_length: int | None = None
    max_length: int | None = None
    pattern: str | None = None
    max_digits: int | None = None
    decimal_places: int | None = None
    discriminator: str | None = None
    order: tuple[str, ...] = ()

    @property
    def limited(self) -> bool:
        return replace(self, discriminator=None, order=()) != Constraints()

    def rank(self, member: Type) -> int:
        text = show(member)
        return self.order.index(text) if text in self.order else len(self.order)


@dataclass(frozen=True)
class Serialization:
    func: str
    type: Type
    returns: ast.expr | None
    json_only: bool = False
    inner: bool = False
    default: tuple[object, ...] | None = None


FLAG_BITS = 63


def flag_words(base: str, count: int) -> list[str]:
    return [f"{base}{word or ''}" for word in range(max(count - 1, 0) // FLAG_BITS + 1)]


def flag_masks(base: str, given: list[bool]) -> dict[str, int]:
    masks = dict.fromkeys(flag_words(base, len(given)), 0)
    for word, bit in (flag_of(base, i) for i, marked in enumerate(given) if marked):
        masks[word] |= bit
    return masks


def flag_of(base: str, index: int) -> tuple[str, int]:
    return f"{base}{index // FLAG_BITS or ''}", 1 << index % FLAG_BITS


@dataclass
class ModelField:
    name: str
    type: Type
    node: ast.AST
    alias: str | None = None
    default: ast.expr | None = None
    default_factory: ast.expr | None = None
    constraints: Constraints = field(default_factory=Constraints)
    title: str | None = None
    description: str | None = None
    examples: list[object] = field(default_factory=list)
    deprecated: bool = False
    exclude: bool = False
    frozen: bool = False
    serialization_alias: str | None = None
    include_in_schema: bool = True
    openapi_examples: dict[str, object] | None = None
    convert_underscores: bool = True
    strip: bool = False
    choices: tuple[str, ...] = ()
    schema_extra: dict[str, object] = field(default_factory=dict)
    untyped: bool = False
    serializer: Serialization | None = None
    enforced: Constraints | None = None
    file: bool = False
    written: ast.expr | None = None

    @property
    def checks(self) -> Constraints:
        return self.enforced if self.enforced is not None else self.constraints

    @property
    def required(self) -> bool:
        return self.default is None and self.default_factory is None

    @property
    def key(self) -> str:
        return self.alias or self.name

    @property
    def shown_key(self) -> str:
        return self.serialization_alias or self.name


@dataclass(frozen=True)
class ComputedField:
    name: str
    func: str
    type: Type
    alias: str | None = None
    title: str | None = None
    description: str | None = None
    returns: ast.expr | None = None

    @property
    def shown_key(self) -> str:
        return self.alias or self.name


@dataclass
class Model:
    name: str
    fields: list[ModelField]
    node: ast.ClassDef
    doc: str | None = None
    extra: str = "ignore"
    field_validators: dict[str, list[str]] = field(default_factory=dict)
    model_validators: list[str] = field(default_factory=list)
    before_validators: dict[str, list[str]] = field(default_factory=dict)
    computed: list[ComputedField] = field(default_factory=list)
    default_functions: dict[str, str] = field(default_factory=dict)
    populate_by_name: bool = False
    frozen: bool = False
    from_attributes: bool = False
    str_strip_whitespace: bool = False
    title: str | None = None
    dataclass: bool = False
    tracked: bool = False
    json_schema_extra: dict[str, object] = field(default_factory=dict)
    privates: list[ModelField] = field(default_factory=list)
    root: bool = False
    serializer: Serialization | None = None
    validate_default: bool = False
    val_json_bytes: str = "utf8"
    ser_json_bytes: str = "utf8"
    str_min_length: int | None = None
    str_max_length: int | None = None

    def accepted_keys(self, info: ModelField) -> list[str]:
        keys = list(info.choices) or [info.key]
        return [*keys, info.name] if self.populate_by_name and info.name not in keys else keys

    def tag_values(self, key: str) -> list[str] | None:
        tag = next((f.type for f in self.fields if f.key == key), None)
        return [str(v) for v in tag.values] if isinstance(tag, LitT) and tag.name == "str" else None


@dataclass(frozen=True)
class EnumShape:
    values: Mapping[str, object]
    doc: str | None = None


@dataclass(frozen=True)
class RecordShape:
    type: NamedT
    defaults: tuple[ast.expr | None, ...]


@dataclass
class Definitions:
    models: dict[str, Model] = field(default_factory=dict)
    enums: dict[str, EnumShape] = field(default_factory=dict)
    records: dict[str, RecordShape] = field(default_factory=dict)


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


@dataclass(frozen=True)
class DumpEntry:
    name: str
    sub: "DumpNode | None" = None


@dataclass(frozen=True)
class DumpNode:
    entries: tuple[DumpEntry, ...]


@dataclass(frozen=True)
class DumpSpec:
    include: DumpNode | None = None
    exclude: DumpNode | None = None


@dataclass
class ModelFlags:
    exclude_unset: bool = False
    exclude_defaults: bool = False
    exclude_none: bool = False
    by_alias: bool = True
    include: tuple[str, ...] | None = None
    exclude: tuple[str, ...] = ()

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
class Answer:
    spec: RouteSpec


@dataclass
class WebServer:
    app: WebApp
    specs: list[RouteSpec]
    host: str = "127.0.0.1"
    port: int = 8000
    info: bool = True
    access: bool = True
    reads: list[Read] = field(default_factory=list)
    answers: list[Answer] = field(default_factory=list)
    request_state: bool = False
    files: bool = False
    apps: list[WebApp] = field(default_factory=list)
    ping_ms: int = 15000
    raw_bodies: bool = False


def hook_names(m: Model) -> list[str]:
    checked = [
        name for table in (m.field_validators, m.before_validators) for names in table.values() for name in names
    ]
    served = [f.serializer for f in m.fields if f.serializer is not None]
    served += [m.serializer] if m.serializer is not None else []
    return [
        *checked,
        *m.model_validators,
        *m.default_functions.values(),
        *(c.func for c in m.computed),
        *(s.func for s in served),
    ]
