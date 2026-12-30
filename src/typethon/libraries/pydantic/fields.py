import ast
import copy
import re
from collections.abc import Callable, Container, Iterable, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, span_of
from typethon.libraries.decimal.library import LIBRARY as DECIMAL
from typethon.libraries.pydantic.email_tables import EMAIL
from typethon.libraries.pydantic.limits import (
    DIGIT_KEYS,
    LIMITS,
    ZONED,
    Unchanging,
    base_and_limits,
    limit_settings,
    limited_names,
    text_setting,
)
from typethon.libraries.pydantic.types import HOOK_NAMES, expand, joined, nullable_member
from typethon.libraries.uuid.library import LIBRARY as UUID
from typethon.syntax.annotation_parts import annotated_parts, generic_name, named_base
from typethon.syntax.astutil import placed, relocated
from typethon.syntax.calls import keyword_items
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import is_ellipsis, named, string_literal
from typethon.syntax.walk import copied
from typethon.validate.dataclass_shape import FACTORY_SHAPE, flag_value

LATER_KEYS = (
    ("gt", "ge", "lt", "le"),
    ("multiple_of",),
    ("min_length", "max_length"),
    ("strip_whitespace",),
    ("to_upper",),
    ("to_lower",),
    ("pattern",),
    DIGIT_KEYS,
)
FIELD_KEYS = {
    "default",
    "default_factory",
    "alias",
    "validation_alias",
    "serialization_alias",
    "title",
    "description",
    "examples",
    "deprecated",
    "exclude",
    "frozen",
    "pattern",
    "discriminator",
    "repr",
    "json_schema_extra",
    "init",
    "init_var",
    "kw_only",
    "validate_default",
    *LIMITS,
}
CONFIG_KEYS = (
    "extra",
    "frozen",
    "populate_by_name",
    "from_attributes",
    "str_strip_whitespace",
    "alias_generator",
    "title",
    "protected_namespaces",
    "json_schema_extra",
    "str_to_lower",
    "str_to_upper",
    "str_min_length",
    "str_max_length",
    "validate_default",
    "validate_assignment",
    "arbitrary_types_allowed",
    "val_json_bytes",
    "ser_json_bytes",
)
BOOLEAN_CONFIG = (
    "frozen",
    "populate_by_name",
    "from_attributes",
    "str_strip_whitespace",
    "str_to_lower",
    "str_to_upper",
    "validate_default",
    "validate_assignment",
    "arbitrary_types_allowed",
)
STRING_LENGTHS = ("str_min_length", "str_max_length")
BYTES_CONFIG = ("val_json_bytes", "ser_json_bytes")
EXTRAS = ("ignore", "forbid", "allow")
EXTRA = "model_extra"
REFUSED_CONFIG = {
    "use_enum_values": "stores the value of an enum member in place of the member, so a field annotated with the enum "
    "would hold a `str` or `int`; annotate the field with the value's type and read `.value` where the enum is needed",
    "strict": "turns off the conversions of pydantic's lax mode, which typethon's readers keep; give a `Field` or "
    "`Annotated` the type it must have instead",
    "revalidate_instances": "validates a model object again where it is given as a field, which typed code never needs",
    "coerce_numbers_to_str": "accepts a number where a `str` is expected, which a typed call never passes",
    "json_encoders": "writes a type by a function; write a `field_serializer` for each field of the type",
}
RENAMED_CONFIG = {"validate_by_name": "populate_by_name"}
ASSIGN_SETTER = "$set_"
UNCHANGING = Unchanging((*DECIMAL.unchanging, *UUID.unchanging, EMAIL.label))
CASES = {"to_lower": "lower", "to_upper": "upper"}
STRING_KEYS = ("min_length", "max_length", "pattern", "strip_whitespace", *CASES)
ALIAS_GENERATORS = ("to_camel", "to_pascal", "to_snake")


def decimal_text(v: int | float) -> str:
    return str(Decimal(str(v)))


SCALARS = ("int", "float", "bool", "str", "Decimal")
SIZED = {"list": "List", "set": "Set", "frozenset": "Frozenset", "dict": "Dictionary", "tuple": "Tuple"}
SECRET = "SecretStr"
COUNTED = {**SIZED, SECRET: "Value"}
FACTORIES = {"list": "[]", "dict": "{}", "set": "set()"}
DEFAULT = "$model_default_"
SERIALIZE = "$model_ser_"
N = TypeVar("N", bound=ast.AST)
SNAKE_STEPS = (
    (r"([A-Z]+)([A-Z][a-z])", r"\1_\2"),
    (r"([a-z])([A-Z])", r"\1_\2"),
    (r"([0-9])([A-Z])", r"\1_\2"),
    (r"([a-z])([0-9])", r"\1_\2"),
)

DATACLASS_MODEL = "pydantic_dataclass"
V1, ALWAYS, REPLACED = "pydantic_v1", "pydantic_always", "pydantic_replaced"
POST_INIT, READY = "model_post_init", "$model_ready"


@dataclass
class Later:
    node: ast.expr
    limits: dict[str, int | float]
    pattern: str | None
    change: str | None
    pattern_at: int = 0


@dataclass
class FieldDecl:
    name: str
    annotation: ast.expr
    node: ast.AnnAssign
    default: ast.expr | None = None
    default_factory: ast.expr | None = None
    alias: str | None = None
    serialization_alias: str | None = None
    title: str | None = None
    description: str | None = None
    examples: list[object] = field(default_factory=list)
    deprecated: bool = False
    exclude: bool = False
    frozen: bool = False
    limits: dict[str, int | float] = field(default_factory=dict)
    pattern: str | None = None
    strip: bool = False
    discriminator: str | None = None
    root: bool = False
    choices: tuple[str, ...] = ()
    schema_extra: dict[str, object] = field(default_factory=dict)
    shown: bool = True
    hooks: list[ast.Call | Later] = field(default_factory=list)
    config_limits: dict[str, int] = field(default_factory=dict)
    written: ast.expr | None = None
    pattern_at: int = 0
    keyed: bool = False
    detailed: bool = False
    given: str | None = None
    later: bool = False
    validate_default: bool | None = None
    aliased: bool = False
    held: str = ""
    place: str = ""
    spot: str = ""
    inner: "dict[str, FieldDecl]" = field(default_factory=dict)

    @property
    def value(self) -> str:
        return self.place or f"self.{self.name}"

    def takes_key(self, key: str | None, by_name: bool) -> bool:
        return self.alias == key or key in self.choices or (self.name == key and (self.alias is None or by_name))

    @property
    def required(self) -> bool:
        return self.default is None and self.default_factory is None

    @property
    def filled(self) -> ast.expr | None:
        return self.default if self.default is not None else self.default_factory


@dataclass
class Config:
    extra: str = "ignore"
    frozen: bool = False
    populate_by_name: bool = False
    from_attributes: bool = False
    str_strip_whitespace: bool = False
    alias_generator: str | None = None
    title: str | None = None
    json_schema_extra: dict[str, object] = field(default_factory=dict)
    str_to_lower: bool = False
    str_to_upper: bool = False
    str_min_length: int | None = None
    str_max_length: int | None = None
    validate_default: bool = False
    validate_assignment: bool = False
    arbitrary_types_allowed: bool = False
    val_json_bytes: str = "utf8"
    ser_json_bytes: str = "utf8"

    def takes(self, key: str, value: ast.expr) -> bool:
        return False


@dataclass
class Validator:
    name: str
    fields: tuple[str, ...]
    mode: str
    node: ast.FunctionDef
    reads: tuple[str, ...] = ()
    named: bool = False
    raw: bool = False
    wrapper: ast.FunctionDef | None = None
    later: Later | None = None
    every: bool = False


@dataclass
class SerializerDecl:
    name: str
    field: str
    json_only: bool
    node: ast.FunctionDef
    inner: bool = False
    default: tuple[object, ...] | None = None


@dataclass(frozen=True)
class ComputedDecl:
    name: str
    alias: str | None = None
    shown: bool = True
    title: str | None = None
    description: str | None = None


@dataclass
class ModelDecl:
    node: ast.ClassDef
    base: str | None
    fields: list[FieldDecl]
    config: Config
    validators: list[Validator] = field(default_factory=list)
    model_validators: list[ast.FunctionDef] = field(default_factory=list)
    before_models: list[ast.FunctionDef] = field(default_factory=list)
    computed: list[ComputedDecl] = field(default_factory=list)
    doc: str | None = None
    type_vars: tuple[str, ...] = ()
    built_defaults: list[str] = field(default_factory=list)
    tracked: bool = False
    privates: list[FieldDecl] = field(default_factory=list)
    root: bool = False
    serializers: dict[str, SerializerDecl] = field(default_factory=dict)
    whole: SerializerDecl | None = None
    detailed: bool = False
    shares: tuple[str, ...] = ()
    kind: "ModelKind | None" = None
    methods: frozenset[str] = frozenset()
    decorated: dict[str, ast.FunctionDef] = field(default_factory=dict)
    diverges: bool = False

    @property
    def name(self) -> str:
        return self.node.name

    @property
    def read_by_json(self) -> list[str]:
        named = [*self.computed, *self.serializers.values(), *([] if self.whole is None else [self.whole])]
        return [d.name for d in (*self.model_validators, *self.validators, *named)]

    def by_name(self, name: str) -> FieldDecl | None:
        return next((f for f in self.fields if f.name == name), None)


FieldOf = Callable[[ast.keyword], FieldDecl]
Fitted = Callable[[ast.expr, FieldDecl], ast.expr]


@dataclass(frozen=True)
class ModelKind:
    module: str
    provides: tuple[str, ...]
    base: str
    options: str
    config: Callable[[], Config]
    call: Callable[[ast.Call, ModelDecl, FieldOf, Fitted], ast.expr]
    methods: Callable[[ModelDecl, Mapping[str, ModelDecl]], list[ast.FunctionDef]]
    support: str
    imports: tuple[str, ...]


@dataclass(frozen=True)
class ModelKinds:
    added: tuple[ModelKind, ...] = ()

    @property
    def roots(self) -> tuple[str, ...]:
        return ("BaseModel", "RootModel", *(kind.base for kind in self.added))

    @property
    def modules(self) -> tuple[str, ...]:
        return ("pydantic", *(kind.module for kind in self.added))

    @property
    def options(self) -> tuple[str, ...]:
        return ("ConfigDict", *(kind.options for kind in self.added))

    def named(self, base: str | None) -> ModelKind | None:
        return next((kind for kind in self.added if kind.base == base), None)

    def used(self, decls: Iterable[ModelDecl]) -> list[ModelKind]:
        found = [decl.kind for decl in decls]
        return [kind for kind in self.added if any(kind is other for other in found)]


def parsed_expression(text: str, at: ast.AST) -> ast.expr:
    return relocated(ast.parse(text, mode="eval").body, at)


def field_call(e: ast.expr | None) -> ast.Call | None:
    return e if isinstance(e, ast.Call) and named(e.func, ("Field",)) else None


def field_settings(call: ast.Call) -> dict[str, ast.expr]:
    values: dict[str, ast.expr] = {}
    if len(call.args) > 1:
        raise error_at(call.args[1], Code.INVALID_ARGUMENTS, "`Field` takes only the default as a positional argument")
    if call.args:
        values["default"] = call.args[0]
    for kw in call.keywords:
        if kw.arg is None or kw.arg not in FIELD_KEYS:
            allowed = ", ".join(sorted(key for key in FIELD_KEYS if key != ZONED))
            raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, f"`Field` takes {allowed}; typethon has no more")
        values[kw.arg] = kw.value
    return values


def string_settings(call: ast.Call) -> dict[str, ast.expr]:
    if call.args:
        raise error_at(call.args[0], Code.INVALID_ARGUMENTS, "`StringConstraints` takes keyword arguments only")
    values: dict[str, ast.expr] = {}
    for kw in call.keywords:
        if kw.arg is None or kw.arg not in STRING_KEYS:
            message = f"`StringConstraints` takes {', '.join(STRING_KEYS)}; typethon has no more"
            raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, message)
        values[kw.arg] = kw.value
    return values


def flag_setting(values: dict[str, ast.expr], key: str) -> bool:
    value = values.get(key)
    if value is None:
        return False
    if not isinstance(value, ast.Constant) or not isinstance(value.value, bool | str):
        raise error_at(
            value, Code.INVALID_ARGUMENT_TYPE, f"`{key}` is `True`, `False` or a message, known at compile time"
        )
    return bool(value.value)


def example_settings(values: dict[str, ast.expr]) -> list[object]:
    value = values.get("examples")
    if value is None:
        return []
    try:
        found = ast.literal_eval(value)
    except ValueError:
        found = None
    if not isinstance(found, list):
        message = "`examples` is a list of literals or a module constant that holds one, known at compile time"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
    return found


def float_default(default: ast.expr, annotation: ast.expr) -> ast.expr:
    value = default.value if isinstance(default, ast.Constant) else None
    if isinstance(value, int) and not isinstance(value, bool) and kind_of(core_of(annotation)[0]) == "float":
        return placed(ast.Constant(float(value)), default)
    return default


def factory_expression(factory: ast.expr) -> ast.expr:
    if isinstance(factory, ast.Name) and factory.id in FACTORIES:
        return parsed_expression(FACTORIES[factory.id], factory)
    if isinstance(factory, ast.Lambda) and not factory.args.args:
        return copied(factory.body)
    if isinstance(factory, ast.Name | ast.Attribute):
        return relocated(ast.Call(copied(factory), [], []), factory)
    raise error_at(factory, Code.INVALID_ARGUMENT_TYPE, FACTORY_SHAPE)


def choices_of(values: dict[str, ast.expr]) -> tuple[str, ...]:
    value = values.get("validation_alias")
    if not isinstance(value, ast.Call):
        return ()
    names = [string_literal(a) for a in value.args]
    if not named(value.func, ("AliasChoices",)) or not names or None in names or value.keywords:
        message = "`validation_alias` is a string or `AliasChoices(...)` of strings"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
    return tuple(n for n in names if n is not None)


def aliases_of(values: dict[str, ast.expr]) -> tuple[str | None, str | None]:
    alias = text_setting(values, "alias")
    choices = choices_of(values)
    validation = choices[0] if choices else text_setting(values, "validation_alias")
    serialization = text_setting(values, "serialization_alias")
    first = validation or alias
    return first, serialization or alias


def secret_text(annotation: ast.expr, default: ast.expr) -> bool:
    return named(core_of(annotation)[0], ("SecretStr",)) and string_literal(default) is not None


def set_aliases(decl: FieldDecl, values: dict[str, ast.expr]) -> None:
    decl.alias, decl.serialization_alias = aliases_of(values)
    decl.aliased = decl.alias is not None or decl.serialization_alias is not None
    choices = choices_of(values)
    decl.choices = choices if len(choices) > 1 else ()


def build_field(name: str, annotation: ast.expr, node: ast.AnnAssign, values: dict[str, ast.expr]) -> FieldDecl:
    decl = FieldDecl(name, annotation, node)
    default, factory = values.get("default"), values.get("default_factory")
    if default is not None and factory is not None:
        raise error_at(node, Code.INVALID_ARGUMENTS, "`default` and `default_factory` cannot be used together")
    if default is not None and not is_ellipsis(default):
        shown = float_default(default, annotation)
        decl.written, decl.default = None if shown is default else default, copied(shown)
    if factory is not None:
        decl.default_factory = factory_expression(factory)
    if decl.default is not None and secret_text(annotation, decl.default):
        message = "the default of a `SecretStr` field is `SecretStr(...)`, as pydantic keeps a default as written"
        raise error_at(decl.default, Code.INVALID_ARGUMENTS, message)
    set_aliases(decl, values)
    decl.title, decl.description = text_setting(values, "title"), text_setting(values, "description")
    decl.examples = example_settings(values)
    decl.deprecated, decl.exclude = flag_setting(values, "deprecated"), flag_setting(values, "exclude")
    decl.frozen = flag_setting(values, "frozen")
    decl.limits, decl.pattern = limit_settings(values), text_setting(values, "pattern")
    decl.inner = {name: limited_item(decl, name) for name in sorted(limited_names(annotation))}
    decl.strip, decl.discriminator = flag_setting(values, "strip_whitespace"), text_setting(values, "discriminator")
    decl.shown = flag_setting(values, "repr") if "repr" in values else True
    decl.validate_default = flag_setting(values, "validate_default") if "validate_default" in values else None
    decl.schema_extra = schema_extra(values["json_schema_extra"]) if "json_schema_extra" in values else {}
    return decl


def limited_item(f: FieldDecl, name: str) -> FieldDecl:
    base, limits = base_and_limits(name)
    pattern = limits.pop("pattern", None)
    numbers = {key: value for key, value in limits.items() if not isinstance(value, str)}
    item = FieldDecl(f.name, placed(ast.Name(base, ast.Load()), f.annotation), f.node, limits=numbers)
    item.pattern = None if pattern is None else str(pattern)
    return item


def text_change(values: dict[str, ast.expr]) -> str | None:
    changes = {"strip_whitespace": "strip", **CASES}
    return next((change for key, change in changes.items() if flag_setting(values, key)), None)


def later_limits(node: ast.expr, values: dict[str, ast.expr]) -> list[Later]:
    found = [{key: values.pop(key) for key in keys if key in values} for keys in LATER_KEYS]
    return [
        Later(node, limit_settings(held), text_setting(held, "pattern"), text_change(held)) for held in found if held
    ]


def metadata_settings(meta: ast.expr) -> dict[str, ast.expr]:
    call = field_call(meta)
    if call is not None:
        return field_settings(call)
    if isinstance(meta, ast.Call) and named(meta.func, ("StringConstraints",)):
        return string_settings(meta)
    held = "`Field(...)`, `StringConstraints`, `AfterValidator`, `BeforeValidator` and `PlainSerializer`"
    raise error_at(meta, Code.UNSUPPORTED_SYNTAX, f"`Annotated[...]` of a model field holds {held}")


def parse_field(item: ast.AnnAssign) -> FieldDecl:
    assert isinstance(item.target, ast.Name)
    annotation, metadata = annotated_parts(item.annotation)
    annotation, limits = expand(annotation)
    values: dict[str, ast.expr] = {}
    hooks: list[ast.Call | Later] = []
    changed = False
    for meta in metadata:
        if isinstance(meta, ast.Call) and named(meta.func, HOOK_NAMES):
            hooks.append(meta)
            changed = changed or not named(meta.func, ("PlainSerializer",))
            continue
        found = metadata_settings(meta)
        hooks += later_limits(meta, found) if changed else []
        values = joined(values, found) if field_call(meta) is None else values | found
    call = field_call(item.value)
    if call is not None:
        values |= field_settings(call)
    elif item.value is not None:
        values["default"] = item.value
    case = text_change({key: values.pop(key) for key in CASES if key in values})
    decl = build_field(item.target.id, annotation, item, joined(limits, values))
    decl.hooks = hooks if case is None else [Later(item.annotation, {}, None, case), *hooks]
    return decl


def failed_setting(item: ast.AnnAssign, call: ast.Call) -> tuple[CompileError, ast.keyword] | None:
    try:
        parse_field(copied(item))
    except CompileError as e:
        at = {d.span for d in e.diagnostics}
        given = [kw for kw in call.keywords if kw.arg not in (None, "default", "default_factory")]
        return next(((e, kw) for kw in given if span_of(kw.value) in at), None)
    return None


def take_failed_settings(node: ast.ClassDef, errors: Diagnostics) -> None:
    for item in node.body:
        call = field_call(item.value) if isinstance(item, ast.AnnAssign) else None
        while call is not None and isinstance(item, ast.AnnAssign) and (failed := failed_setting(item, call)):
            errors.record(failed[0])
            errors.mended.add(span_of(failed[1].value))
            call.keywords.remove(failed[1])


def private_call(e: ast.expr | None) -> ast.Call | None:
    return e if isinstance(e, ast.Call) and named(e.func, ("PrivateAttr",)) else None


def parse_private(item: ast.AnnAssign) -> FieldDecl:
    call = private_call(item.value)
    values = {} if item.value is None else {"default": item.value}
    if call is not None:
        given = keyword_items(call.keywords)
        if call.args or given is None or given.keys() - {"default", "default_factory"}:
            raise error_at(call, Code.UNSUPPORTED_SYNTAX, "`PrivateAttr` takes `default` or `default_factory`")
        values = given
    if "default" not in values and "default_factory" not in values:
        message = "a private attribute has a default, as `_count: int = 0`, because pydantic leaves it unset"
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, message)
    return build_field(field_name(item), item.annotation, item, values)


def checked_later(f: FieldDecl, later: Later) -> FieldDecl:
    held = replace(f, limits=later.limits, pattern=later.pattern, pattern_at=later.pattern_at)
    return replace(held, config_limits={}, discriminator=None, later=True)


def with_later(f: FieldDecl) -> FieldDecl:
    for later in later_in(f):
        f = replace(f, limits={**f.limits, **later.limits})
    return f


def later_in(f: FieldDecl) -> list[Later]:
    return [hook for hook in f.hooks if isinstance(hook, Later)]


def validators_of(decl: ModelDecl, target: str, mode: str) -> list[Validator]:
    found = [v for v in decl.validators if v.mode == mode and target in v.fields]
    return found[::-1] if mode == "before" else found


def after_validators(decl: ModelDecl, target: str) -> list[Validator]:
    return validators_of(decl, target, "after")


def raw_validators(decl: ModelDecl, target: str) -> list[Validator]:
    return [v for v in validators_of(decl, target, "before") if v.raw]


def typed_validators(decl: ModelDecl, target: str) -> list[Validator]:
    return [v for v in validators_of(decl, target, "before") if not v.raw]


def stage_of(decl: ModelDecl, target: str, after: Validator) -> int:
    order = decl.validators
    return sum(order.index(v) > order.index(after) for v in raw_validators(decl, target))


def is_v1(item: ast.FunctionDef) -> bool:
    return V1 in vars(item)


def checks_default(decl: ModelDecl, f: FieldDecl) -> bool:
    return decl.config.validate_default if f.validate_default is None else f.validate_default


def with_defaults_checked(fields: list[FieldDecl], validators: list[Validator]) -> list[FieldDecl]:
    checked = {name for v in validators if vars(v.node).get(ALWAYS) for name in v.fields}
    return [replace(f, validate_default=True) if f.name in checked else f for f in fields]


def core_of(annotation: ast.expr) -> tuple[ast.expr, bool]:
    member = nullable_member(annotation)
    return (annotation, False) if member is None else (core_of(member)[0], True)


def kind_of(core: ast.expr) -> str:
    if isinstance(core, ast.Name) and core.id in (*SCALARS, SECRET):
        return core.id
    name = generic_name(core)
    return name if name in SIZED else "other"


def type_name(core: ast.expr) -> str | None:
    kind = kind_of(core)
    if kind != "other":
        return kind
    name = named_base(core)
    return "str" if name == "EmailStr" else name


def to_pascal(snake: str) -> str:
    return re.sub("([0-9A-Za-z])_(?=[0-9A-Z])", lambda m: m.group(1), snake.title())


def to_camel(snake: str) -> str:
    if re.match("^[a-z]+[A-Za-z0-9]*$", snake) and not re.search(r"\d[a-z]", snake):
        return snake
    return re.sub("(^_*[A-Z])", lambda m: m.group(1).lower(), to_pascal(snake))


def to_snake(camel: str) -> str:
    for pattern, replacement in SNAKE_STEPS:
        camel = re.sub(pattern, replacement, camel)
    return camel.replace("-", "_").lower()


GENERATORS = {"to_camel": to_camel, "to_pascal": to_pascal, "to_snake": to_snake}


def config_items(value: ast.expr, makers: Container[str]) -> dict[str, ast.expr]:
    if isinstance(value, ast.Call) and named(value.func, makers) and not value.args:
        items = keyword_items(value.keywords)
        if items is not None:
            return items
    if isinstance(value, ast.Dict):
        found = {string_literal(k): v for k, v in zip(value.keys, value.values, strict=True) if k is not None}
        if None not in found and len(found) == len(value.keys):
            return {key: v for key, v in found.items() if key is not None}
    raise error_at(value, Code.UNSUPPORTED_SYNTAX, "`model_config` is `ConfigDict(...)` with keyword arguments")


WRITTEN_TABLE = "`{name}` is a dict with text keys, written out"


def text_keyed(at: ast.expr, value: object, shape: str) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
        raise error_at(at, Code.INVALID_ARGUMENT_TYPE, shape)
    return {str(k): v for k, v in value.items()}


def schema_extra(value: ast.expr) -> dict[str, object]:
    try:
        found = ast.literal_eval(value)
    except ValueError:
        found = None
    return text_keyed(value, found, "`json_schema_extra` is a dict of literals, known at compile time")


def string_length(value: ast.expr, key: str) -> int:
    found = value.value if isinstance(value, ast.Constant) else None
    if not isinstance(found, int) or isinstance(found, bool) or found < 0:
        raise error_at(
            value, Code.INVALID_ARGUMENT_TYPE, f"`{key}` is a whole number of at least 0, known when compiled"
        )
    return found


def set_config(config: Config, key: str, value: ast.expr) -> None:
    key = RENAMED_CONFIG.get(key, key)
    if config.takes(key, value):
        return
    if key in REFUSED_CONFIG:
        raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{key}` {REFUSED_CONFIG[key]}")
    if key not in CONFIG_KEYS:
        known = ", ".join(CONFIG_KEYS)
        raise error_at(
            value, Code.UNSUPPORTED_SYNTAX, f"`{key}` is not a supported model setting; typethon reads {known}"
        )
    if key in BOOLEAN_CONFIG:
        setattr(config, key, flag_value(value, key))
    elif key in STRING_LENGTHS:
        setattr(config, key, string_length(value, key))
    elif key == "extra":
        config.extra = extra_mode(value)
    else:
        set_named_config(config, key, value)


def extra_mode(value: ast.expr) -> str:
    extra = string_literal(value)
    if extra not in EXTRAS:
        raise error_at(value, Code.UNSUPPORTED_SYNTAX, '`extra` is "ignore", "forbid" or "allow"')
    return extra


def bytes_encoding(value: ast.expr, key: str) -> str:
    found = string_literal(value)
    if found == "hex":
        raise error_at(value, Code.UNSUPPORTED_SYNTAX, f'`{key}` is "utf8" or "base64"; typethon does not read "hex"')
    if found not in ("utf8", "base64"):
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, f'`{key}` is "utf8" or "base64", written out')
    return found


def set_named_config(config: Config, key: str, value: ast.expr) -> None:
    if key == "alias_generator":
        if not isinstance(value, ast.Name) or value.id not in ALIAS_GENERATORS:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, "`alias_generator` is `to_camel`, `to_pascal` or `to_snake`")
        config.alias_generator = value.id
    elif key in BYTES_CONFIG:
        setattr(config, key, bytes_encoding(value, key))
    elif key == "title":
        config.title = string_literal(value)
    elif key == "json_schema_extra":
        config.json_schema_extra = schema_extra(value)


def apply_config(base: Config, items: dict[str, ast.expr]) -> Config:
    config = copy.copy(base)
    for key, value in items.items():
        set_config(config, key, value)
    return config


def generated_alias(config: Config, name: str) -> str | None:
    if config.alias_generator is None:
        return None
    alias = GENERATORS[config.alias_generator](name)
    return None if alias == name else alias


def with_aliases(decl: FieldDecl, config: Config) -> FieldDecl:
    if config.alias_generator is None:
        return decl
    made = generated_alias(config, decl.name)
    if not decl.aliased:
        return replace(decl, alias=made, serialization_alias=made)
    return replace(decl, alias=decl.alias or made, serialization_alias=decl.serialization_alias or made)


def served_by(decl: ModelDecl) -> list[SerializerDecl]:
    return [*decl.serializers.values(), *([decl.whole] if decl.whole is not None else [])]
