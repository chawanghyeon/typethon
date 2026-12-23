import ast
import copy
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.models.types import expand, joined, nullable_member
from typethon.syntax.annotation_parts import annotated_parts
from typethon.syntax.astutil import (
    field_name,
    generic_name,
    head_name,
    is_ellipsis,
    is_number,
    keyword_items,
    named,
    placed,
    string_literal,
)
from typethon.syntax.walk import copied, walk
from typethon.validate.dataclass_shape import FACTORY_SHAPE, flag_value

DIGIT_KEYS = ("max_digits", "decimal_places")
LIMITS = ("gt", "ge", "lt", "le", "multiple_of", "min_length", "max_length", *DIGIT_KEYS)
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
}
RENAMED_CONFIG = {"validate_by_name": "populate_by_name"}
ASSIGN_SETTER = "__set_"
HOOK_NAMES = ("AfterValidator", "BeforeValidator", "PlainSerializer")
STRING_KEYS = ("min_length", "max_length", "pattern", "strip_whitespace")
SETTINGS_KEYS = ("env_prefix", "env_file", "env_file_encoding", "case_sensitive", "env_ignore_empty")
SETTINGS_REJECTED = {
    "env_nested_delimiter": "splits one variable into the fields of a nested model; give the value as JSON",
    "secrets_dir": "reads files of a folder as values, which typethon does not do",
    "env_parse_none_str": "turns a text into `None`, which typethon does not do",
    "env_parse_enums": "parses enum names, which typethon does not do",
    "nested_model_default_partial_update": "merges a nested default, which typethon does not do",
    "settings_customise_sources": "chooses the sources of a field, which typethon does not do",
}
ALIAS_GENERATORS = ("to_camel", "to_pascal", "to_snake")


def decimal_text(v: int | float) -> str:
    return str(Decimal(str(v)))


SCALARS = ("int", "float", "bool", "str", "Decimal")
SIZED = {"list": "List", "set": "Set", "dict": "Dictionary", "tuple": "Tuple"}
FACTORIES = {"list": "[]", "dict": "{}", "set": "set()"}
DEFAULT = "model_default_"
SERIALIZE = "model_ser_"
N = TypeVar("N", bound=ast.AST)
SNAKE_STEPS = (
    (r"([A-Z]+)([A-Z][a-z])", r"\1_\2"),
    (r"([a-z])([A-Z])", r"\1_\2"),
    (r"([0-9])([A-Z])", r"\1_\2"),
    (r"([a-z])([0-9])", r"\1_\2"),
)

DATACLASS_MODEL = "pydantic_dataclass"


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
    hooks: list[ast.Call] = field(default_factory=list)
    config_limits: dict[str, int] = field(default_factory=dict)
    written: ast.expr | None = None
    pattern_at: int = 0
    keyed: bool = False
    detailed: bool = False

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
    settings: bool = False
    env_prefix: str = ""
    env_files: tuple[str, ...] = ()
    case_sensitive: bool = False
    env_ignore_empty: bool = False


@dataclass
class Validator:
    name: str
    fields: tuple[str, ...]
    mode: str
    node: ast.FunctionDef
    reads: tuple[str, ...] = ()
    named: bool = False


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

    @property
    def name(self) -> str:
        return self.node.name

    def by_name(self, name: str) -> FieldDecl | None:
        return next((f for f in self.fields if f.name == name), None)


def insert_located(tree: ast.Module, start: int, made: Sequence[ast.stmt], at: ast.AST) -> None:
    tree.body[start:start] = [located(n, at) for n in made]


def located(made: N, at: ast.AST) -> N:
    for node in walk(made):
        if not isinstance(node, ast.expr_context):
            placed(node, at)
    return made


def parsed_expression(text: str, at: ast.AST) -> ast.expr:
    return located(ast.parse(text, mode="eval").body, at)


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
            allowed = ", ".join(sorted(FIELD_KEYS))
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


def text_setting(values: dict[str, ast.expr], key: str) -> str | None:
    value = values.get(key)
    if value is None:
        return None
    text = string_literal(value)
    if text is None:
        message = f"`{key}` is a string literal or a module constant, known when the program is compiled"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
    return text


def flag_setting(values: dict[str, ast.expr], key: str) -> bool:
    value = values.get(key)
    if value is None:
        return False
    if not isinstance(value, ast.Constant) or not isinstance(value.value, bool | str):
        raise error_at(
            value, Code.INVALID_ARGUMENT_TYPE, f"`{key}` is `True`, `False` or a message, known at compile time"
        )
    return bool(value.value)


def limit_settings(values: dict[str, ast.expr]) -> dict[str, int | float]:
    limits: dict[str, int | float] = {}
    for key in LIMITS:
        value = values.get(key)
        if value is None:
            continue
        number = value.value if isinstance(value, ast.Constant) else None
        if not is_number(number):
            message = f"`{key}` is a number literal or a module constant, known at compile time"
            raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
        limits[key] = number
    return limits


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
        return located(ast.Call(copied(factory), [], []), factory)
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
    if "validation_alias" in values and decl.serialization_alias is None:
        decl.serialization_alias = decl.name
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
    decl.strip, decl.discriminator = flag_setting(values, "strip_whitespace"), text_setting(values, "discriminator")
    decl.shown = flag_setting(values, "repr") if "repr" in values else True
    decl.schema_extra = schema_extra(values["json_schema_extra"]) if "json_schema_extra" in values else {}
    return decl


def parse_field(item: ast.AnnAssign) -> FieldDecl:
    assert isinstance(item.target, ast.Name)
    annotation, metadata = annotated_parts(item.annotation)
    annotation, limits = expand(annotation)
    values: dict[str, ast.expr] = {}
    hooks: list[ast.Call] = []
    for meta in metadata:
        call = field_call(meta)
        if isinstance(meta, ast.Call) and named(meta.func, HOOK_NAMES):
            hooks.append(meta)
        elif isinstance(meta, ast.Call) and named(meta.func, ("StringConstraints",)):
            values = joined(values, string_settings(meta))
        elif call is None:
            held = "`Field(...)`, `StringConstraints`, `AfterValidator`, `BeforeValidator` and `PlainSerializer`"
            message = f"`Annotated[...]` of a model field holds {held}"
            raise error_at(meta, Code.UNSUPPORTED_SYNTAX, message)
        else:
            values |= field_settings(call)
    call = field_call(item.value)
    if call is not None:
        values |= field_settings(call)
    elif item.value is not None:
        values["default"] = item.value
    decl = build_field(item.target.id, annotation, item, joined(limits, values))
    decl.hooks = hooks
    return decl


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


def validators_of(decl: ModelDecl, target: str, mode: str) -> list[Validator]:
    found = [v for v in decl.validators if v.mode == mode and target in v.fields]
    return found[::-1] if mode == "before" else found


def core_of(annotation: ast.expr) -> tuple[ast.expr, bool]:
    member = nullable_member(annotation)
    return (annotation, False) if member is None else (core_of(member)[0], True)


def kind_of(core: ast.expr) -> str:
    if isinstance(core, ast.Name) and core.id in SCALARS:
        return core.id
    name = generic_name(core)
    return name if name in SIZED else "other"


def type_name(core: ast.expr) -> str | None:
    kind = kind_of(core)
    if kind != "other":
        return kind
    name = head_name(core)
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


def config_items(value: ast.expr) -> dict[str, ast.expr]:
    if isinstance(value, ast.Call) and named(value.func, ("ConfigDict", "SettingsConfigDict")) and not value.args:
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


def env_files(value: ast.expr) -> tuple[str, ...]:
    text = string_literal(value)
    if text is not None:
        return (text,)
    if isinstance(value, ast.Constant) and value.value is None:
        return ()
    names = [string_literal(e) for e in value.elts] if isinstance(value, ast.Tuple | ast.List) else [None]
    if None in names:
        message = "`env_file` is a text or a tuple of texts, known when the program is compiled"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
    return tuple(n for n in names if n is not None)


def set_settings(config: Config, key: str, value: ast.expr) -> None:
    if key == "env_prefix":
        text = string_literal(value)
        if text is None:
            raise error_at(
                value, Code.INVALID_ARGUMENT_TYPE, "`env_prefix` is a text, known when the program is compiled"
            )
        config.env_prefix = text
    elif key == "env_file":
        config.env_files = env_files(value)
    elif key == "env_file_encoding":
        if string_literal(value) not in ("utf-8", "utf8", "UTF-8"):
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, "`env_file_encoding` is `utf-8`, the text typethon reads")
    else:
        setattr(config, key, flag_value(value, key))


def set_settings_key(config: Config, key: str, value: ast.expr) -> bool:
    if not config.settings:
        return False
    if key in SETTINGS_REJECTED:
        raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{key}` {SETTINGS_REJECTED[key]}")
    if key in SETTINGS_KEYS:
        set_settings(config, key, value)
    return key in SETTINGS_KEYS


def string_length(value: ast.expr, key: str) -> int:
    found = value.value if isinstance(value, ast.Constant) else None
    if not isinstance(found, int) or isinstance(found, bool) or found < 0:
        raise error_at(
            value, Code.INVALID_ARGUMENT_TYPE, f"`{key}` is a whole number of at least 0, known when compiled"
        )
    return found


def set_config(config: Config, key: str, value: ast.expr) -> None:
    key = RENAMED_CONFIG.get(key, key)
    if set_settings_key(config, key, value):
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
    if decl.alias is None:
        decl.alias = generated_alias(config, decl.name)
    if decl.serialization_alias is None:
        decl.serialization_alias = decl.alias
    return decl


def served_by(decl: ModelDecl) -> list[SerializerDecl]:
    return [*decl.serializers.values(), *([decl.whole] if decl.whole is not None else [])]
