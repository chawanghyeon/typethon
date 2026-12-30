import ast
import importlib.metadata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace

from typethon.libraries.json.dump_specs import DumpSpec
from typethon.middle.library import Part
from typethon.middle.program import Program
from typethon.middle.types import Bound, ClassT, FormatT, LitT, Type, UnionT, show

DEFAULT_VERSION = "2.10"
HANDLERS = (("ValueError", "Value error, ", "value_error"), ("AssertionError", "Assertion failed, ", "assertion_error"))
FAILURE, FAILURE_DETAILS = "ValidationError", "$model_details"
INFO_FIELD = "model_field_name"
INFO_HELD = "model_data_"
INFO_KNOWN = "model_has_"
FLAG_BITS = 63


def wrong_limit(limits: Mapping[str, Bound | None], name: str, values: tuple[type, ...]) -> str | None:
    strange = [k for k, v in limits.items() if v is not None and not isinstance(v, values)]
    return f"`{strange[0]}` of a `{name}` is a value of type {either(values)}" if strange else None


def either(values: tuple[type, ...]) -> str:
    return " or ".join(f"`{v.__name__}`" for v in values)


def pydantic_version() -> str:
    try:
        found = importlib.metadata.version("pydantic")
    except importlib.metadata.PackageNotFoundError:
        return DEFAULT_VERSION
    return ".".join(found.split(".")[:2])


@dataclass(frozen=True)
class Constraints:
    gt: Bound | None = None
    ge: Bound | None = None
    lt: Bound | None = None
    le: Bound | None = None
    multiple_of: Bound | None = None
    min_length: int | None = None
    max_length: int | None = None
    pattern: str | None = None
    max_digits: int | None = None
    decimal_places: int | None = None
    discriminator: str | None = None
    order: tuple[str, ...] = ()
    later: bool = False
    zoned: int | None = None
    allow_inf_nan: bool | None = None

    @property
    def limited(self) -> bool:
        return replace(self, discriminator=None, order=(), later=False) != Constraints()

    def rank(self, member: Type) -> int:
        text = show(member)
        return self.order.index(text) if text in self.order else len(self.order)

    def told(self, t: UnionT) -> "Constraints":
        return Constraints(discriminator=t.told_by, order=tuple(map(show, t.declared()))) if t.told_by else self


@dataclass(frozen=True, eq=False)
class LimitedT(FormatT):
    limits: Constraints


@dataclass(frozen=True)
class Serialization:
    func: str
    type: Type
    returns: ast.expr | None
    json_only: bool = False
    inner: bool = False
    default: tuple[object, ...] | None = None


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
    validate_default: bool = False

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
    call: str = ""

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
    val_json_bytes: str = "utf8"
    ser_json_bytes: str = "utf8"
    str_min_length: int | None = None
    str_max_length: int | None = None
    raw_validators: dict[str, list[str]] = field(default_factory=dict)
    after_steps: dict[str, list[tuple[str | Constraints, int]]] = field(default_factory=dict)
    before_models: list[str] = field(default_factory=list)
    typed: bool = False

    @property
    def staged(self) -> list[str]:
        later = [n for n, steps in self.after_steps.items() if any(isinstance(step, Constraints) for step, _ in steps)]
        return list(dict.fromkeys([*self.raw_validators, *later]))

    def accepted_keys(self, info: ModelField) -> list[str]:
        keys = list(info.choices) or [info.key]
        return [*keys, info.name] if self.populate_by_name and info.name not in keys else keys

    def tag(self, name: str) -> ModelField | None:
        return next((f for f in self.fields if f.name == name), None)

    def tag_values(self, name: str) -> list[str] | None:
        tag = self.tag(name)
        read = tag.type if tag is not None else None
        return [str(v) for v in read.values] if isinstance(read, LitT) and read.name == "str" else None


def hook_names(m: Model) -> list[str]:
    tables = (m.field_validators, m.before_validators, m.raw_validators)
    checked = [name for table in tables for names in table.values() for name in names]
    served = [f.serializer for f in m.fields if f.serializer is not None]
    served += [m.serializer] if m.serializer is not None else []
    return [
        *checked,
        *m.before_models,
        *m.model_validators,
        *m.default_functions.values(),
        *(c.func for c in m.computed),
        *(s.func for s in served),
    ]


@dataclass(frozen=True)
class JsonUse:
    written: tuple[Type, ...] = ()
    read: tuple[Type, ...] = ()
    dumped: tuple[Type, ...] = ()
    loaded: tuple[Type, ...] = ()
    constrained: tuple[tuple[Type, Constraints], ...] = ()
    lent: tuple[str, ...] = ()


@dataclass(frozen=True)
class Form:
    read: str
    write: str = ""
    length: str = ""
    label: str = ""


def form_of(forms: Mapping[str, Form], t: Type) -> Form | None:
    if isinstance(t, FormatT):
        return forms.get(t.label)
    return forms.get(t.name) if isinstance(t, ClassT) else None


@dataclass
class Crossing:
    models: dict[str, Model] = field(default_factory=dict)
    forms: Mapping[str, Form] = field(default_factory=dict)
    parts: Callable[[], list[Part]] = list
    needed: bool = False
    drops_defaults: bool = False
    specs: list[DumpSpec] = field(default_factory=list)
    detailed: bool = False


def crossing(prog: Program) -> Crossing:
    found = prog.kept.get("json")
    return found if isinstance(found, Crossing) else Crossing()
