import ast
import base64
import inspect
import re
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence, Set
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, TypeGuard
from uuid import UUID

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.json.crossing import (
    ComputedField,
    Constraints,
    LimitedT,
    Model,
    ModelField,
    Serialization,
    crossing,
)
from typethon.libraries.pydantic.url_types import is_url, rule_of
from typethon.middle.program import Enumeration, Program
from typethon.middle.types import (
    BYTES,
    JSONV,
    Bound,
    ClassT,
    DictT,
    DynT,
    EnumT,
    FormatT,
    ListT,
    LitT,
    NamedT,
    NewT,
    OptT,
    ParamT,
    Prim,
    SetT,
    TupleT,
    Type,
    UnionT,
    components,
    show,
    without_none,
)
from typethon.syntax.annotation_parts import name_of, parametrized, present_members, subscripts, unannotated
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import call_args


@dataclass(frozen=True)
class EnumShape:
    values: Mapping[str, object]
    written: Sequence[object]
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


Json = dict[str, object]

VALIDATION = "validation"
SERIALIZATION = "serialization"
REF_PREFIX = "#/components/schemas/"
SENTINEL = "\0"
PLAIN_ENUM = "An enumeration."
SCALARS = {"int": "integer", "float": "number", "bool": "boolean", "str": "string", "None": "null"}
FORMATS = {
    "datetime": "date-time",
    "date": "date",
    "time": "time",
    "timedelta": "duration",
    "UUID": "uuid",
    "UploadFile": "binary",
}
FIXED: dict[str, Json] = {
    "JsonValue": {},
    "SecretStr": {"type": "string", "writeOnly": True, "format": "password"},
    "NameEmail": {"type": "string", "format": "name-email"},
}
LENGTHS = ("minLength", "maxLength")
JSON_TYPES: dict[type, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    type(None): "null",
}


def null() -> Json:
    return {"type": "null"}


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9.\-_]", "_", name).replace(".", "__")


def component_name(name: str) -> str:
    return normalize_name(parametrized(name, ","))


def title_of(name: str) -> str:
    return name.title().replace("_", " ").strip()


def leaf_name(t: Type) -> str:
    return t.name.rsplit(".", 1)[-1] if isinstance(t, Prim | ClassT | DynT | EnumT) else ""


def is_model_ref(t: Type) -> bool:
    if not isinstance(t, ClassT | DynT) or t == JSONV or is_url(t):
        return False
    return leaf_name(t) not in (*FORMATS, *FIXED, "Decimal")


def is_record(t: Type) -> TypeGuard[NamedT]:
    return isinstance(t, NamedT)


def needs_title(t: Type) -> bool:
    if isinstance(t, OptT):
        return needs_title(t.inner)
    return not isinstance(t, EnumT) and not is_record(t) and not is_model_ref(t)


def duration_text(value: timedelta) -> str:
    total = abs(value)
    fraction = f".{total.microseconds:06}".rstrip("0") if total.microseconds else ""
    seconds, minutes, hours = total.seconds % 60, total.seconds // 60 % 60, total.seconds // 3600
    units = {"Y": total.days // 365, "D": total.days % 365, "H": hours, "M": minutes}
    day, clock = ("".join(f"{units[u]}{u}" for u in part if units[u]) for part in ("YD", "HM"))
    clock += f"{seconds}{fraction}S" if seconds or fraction or not total else ""
    return f"{'-' if value < timedelta() else ''}P{day}{'T' if clock else ''}{clock}"


def library_text(value: date | time | timedelta | Decimal | UUID) -> str:
    if isinstance(value, timedelta):
        return duration_text(value)
    return value.isoformat() if isinstance(value, date | time) else str(value)


def library_value(e: ast.expr) -> object:
    made = MADE.get(name_of(e.func)) if isinstance(e, ast.Call) else None
    if isinstance(e, ast.Call) and name_of(e.func) in EMPTY and not call_args(e):
        return EMPTY[name_of(e.func)]()
    if made is None or not isinstance(e, ast.Call):
        return ast.literal_eval(e)
    named = {kw.arg: ast.literal_eval(kw.value) for kw in e.keywords if kw.arg is not None}
    return made(*map(ast.literal_eval, e.args), **named)


def in_order(value: Set[Any]) -> list[object]:
    try:
        return sorted(value)
    except TypeError:
        return sorted(value, key=repr)


def bytes_text(value: bytes, encoding: str) -> str:
    return base64.urlsafe_b64encode(value).decode() if encoding == "base64" else value.decode()


def jsonable(value: object, encoding: str = "utf8") -> object:
    if isinstance(value, date | time | timedelta | Decimal | UUID):
        return library_text(value)
    if isinstance(value, bytes):
        return bytes_text(value, encoding)
    if isinstance(value, dict):
        return {key: jsonable(item, encoding) for key, item in value.items()}
    if isinstance(value, set | frozenset):
        return jsonable(in_order(value), encoding)
    if isinstance(value, list | tuple):
        return [jsonable(item, encoding) for item in value]
    return value


def args_of(ann: ast.expr | None) -> list[ast.expr]:
    ann = unannotated(ann)
    return subscripts(ann) if isinstance(ann, ast.Subscript) else []


def arg_at(ann: ast.expr | None, index: int) -> ast.expr | None:
    found = args_of(ann)
    return found[index] if index < len(found) else None


def optional_inner(ann: ast.expr | None) -> ast.expr | None:
    found = present_members(ann)
    return found[0] if len(found) == 1 else None


def annotation_of(node: ast.AST) -> ast.expr | None:
    if isinstance(node, ast.AnnAssign | ast.arg):
        return node.annotation
    return node if isinstance(node, ast.expr) else None


def union_pairs(t: UnionT, ann: ast.expr | None) -> list[tuple[Type, ast.expr | None]]:
    written = present_members(ann)
    by_text = {show(m): m for m in t.members}
    matched = [by_text.get(tree_text(a)) for a in written]
    found = [(m, a) for m, a in zip(matched, written, strict=True) if m is not None]
    if len(written) == len(t.members) and len(found) == len(written) and len({m for m, _ in found}) == len(found):
        return [(m, a) for m, a in found]
    return [(m, None) for m in t.declared()]


def literal_values(ann: ast.expr | None) -> list[object] | None:
    ann = unannotated(ann)
    if not (isinstance(ann, ast.Subscript) and name_of(ann.value) == "Literal"):
        return None
    try:
        return [ast.literal_eval(item) for item in subscripts(ann)]
    except ValueError:
        return None


def literal_members(t: Type) -> list[object] | None:
    return [*t.values] if isinstance(t, LitT) else None


def json_type_of(values: list[object]) -> Json:
    kinds = {type(v) for v in values}
    return {"type": JSON_TYPES[next(iter(kinds))]} if len(kinds) == 1 and next(iter(kinds)) in JSON_TYPES else {}


def literal_schema(values: list[object]) -> Json:
    schema: Json = {"const": values[0]} if len(values) == 1 else {"enum": values}
    schema.update(json_type_of(values))
    return schema


def union_of(schemas: list[Json]) -> Json:
    members: list[Json] = []
    for schema in schemas:
        for member in anyof_members(schema):
            if member not in members:
                members.append(member)
    return members[0] if len(members) == 1 else {"anyOf": members}


def anyof_members(schema: Json) -> list[Json]:
    found = schema.get("anyOf")
    return list(found) if len(schema) == 1 and isinstance(found, list) else [schema]


def present_limits(pairs: Iterable[tuple[str, Bound | None]]) -> Json:
    return {key: value for key, value in pairs if value is not None}


def sized(cons: Constraints, low: str, high: str) -> Json:
    pairs = ((low, cons.min_length), (high, cons.max_length))
    return present_limits(pairs)


def number_schema(kind: str, cons: Constraints) -> Json:
    schema: Json = {"type": kind}
    limits = (
        ("multipleOf", cons.multiple_of),
        ("maximum", cons.le),
        ("minimum", cons.ge),
        ("exclusiveMaximum", cons.lt),
        ("exclusiveMinimum", cons.gt),
    )
    return schema | present_limits(limits)


def string_schema(cons: Constraints) -> Json:
    schema: Json = {"type": "string", **sized(cons, *LENGTHS)}
    if cons.pattern is not None:
        schema["pattern"] = cons.pattern
    return schema


def url_schema(t: ClassT) -> Json:
    rule = rule_of(t.name)
    limit = {} if rule.max_length is None else {"maxLength": rule.max_length}
    return {"type": "string", "format": "multi-host-uri" if rule.multi else "uri", "minLength": 1, **limit}


def scalar_schema(t: Prim, cons: Constraints) -> Json | None:
    if t.name == "Any":
        return {}
    if isinstance(t, LimitedT):
        return scalar_schema(Prim(t.name), t.limits)
    if isinstance(t, FormatT):
        return {**string_schema(cons), "format": "email"}
    kind = SCALARS.get(t.name)
    if kind is None:
        return None
    if kind in ("integer", "number"):
        return number_schema(kind, cons)
    return string_schema(cons) if kind == "string" else {"type": kind}


EMPTY = {"list": list, "tuple": tuple, "dict": dict, "set": set, "frozenset": frozenset}
MADE: dict[str, Callable[..., object]] = {
    made.__name__: made for made in (date, time, datetime, timedelta, Decimal, UUID)
}
LIMITS = ("multiple_of", "le", "ge", "lt", "gt")


def decimal_schema(mode: str, cons: Constraints) -> Json:
    text: Json = {"type": "string"}
    if mode == SERIALIZATION:
        return text
    limits = {name: None if value is None else float(value) for name, value in vars(cons).items() if name in LIMITS}
    return {"anyOf": [number_schema("number", replace(cons, **limits)), text]}


def mapping(value: object) -> Json:
    assert isinstance(value, dict)
    return value


def resolved_ref(item: object, names: Mapping[tuple[str, str], str]) -> object:
    if isinstance(item, str) and item.startswith(SENTINEL):
        _, name, mode = item.split(SENTINEL)
        return REF_PREFIX + names[(name, mode)]
    return item


def resolved(value: object, names: Mapping[tuple[str, str], str]) -> object:
    if isinstance(value, dict):
        return {k: resolved_member(k, v, names) for k, v in value.items()}
    if isinstance(value, list):
        return [resolved(item, names) for item in value]
    return value


def resolved_member(key: str, value: object, names: Mapping[tuple[str, str], str]) -> object:
    if key == "$ref":
        return resolved_ref(value, names)
    if key == "mapping" and isinstance(value, dict):
        return {tag: resolved_ref(ref, names) for tag, ref in value.items()}
    return resolved(value, names)


def sorted_like_pydantic(value: object, parent: str | None = None) -> object:
    if isinstance(value, dict):
        keys = list(value) if parent in ("properties", "default") else sorted(value)
        return {key: sorted_like_pydantic(value[key], key) for key in keys}
    if isinstance(value, list):
        return [sorted_like_pydantic(item, parent) for item in value]
    return value


def final_name(key: tuple[str, str], split: set[str]) -> str:
    name, mode = key
    if name not in split:
        return component_name(name)
    return f"{component_name(name)}-{'Input' if mode == VALIDATION else 'Output'}"


def blank_class(name: str) -> ast.ClassDef:
    return ast.ClassDef(name=name, bases=[], keywords=[], body=[], decorator_list=[])


def enum_shape(enum: Enumeration) -> EnumShape:
    return EnumShape(dict(zip(enum.members, enum.values, strict=True)), enum.written_values(), enum.doc)


def definitions_of(prog: Program) -> Definitions:
    return Definitions(
        dict(crossing(prog).models),
        {name: enum_shape(e) for name, e in prog.enums.items()},
        {name: RecordShape(t, tuple(defaults)) for name, (t, defaults) in prog.records.items()},
    )


@dataclass
class SchemaBook:
    named: Definitions
    defs: dict[tuple[str, str], Json] = field(default_factory=dict)
    at: ast.AST = field(default_factory=ast.Pass)
    separate: bool = True
    owner: Model = field(default_factory=lambda: Model("", [], blank_class("")))
    file: bool = False
    pydantic: bool = False

    @contextmanager
    def within(self, model: Model) -> Generator[None]:
        kept, self.owner = self.owner, model
        try:
            yield
        finally:
            self.owner = kept

    @contextmanager
    def filed(self, info: ModelField) -> Generator[None]:
        kept, self.file = self.file, info.file
        try:
            yield
        finally:
            self.file = kept

    def bytes_schema(self, mode: str, cons: Constraints) -> Json:
        schema = string_schema(cons)
        if self.pydantic:
            return {**schema, "format": "base64url" if self.owner.ser_json_bytes == "base64" else "binary"}
        schema["contentMediaType"] = "application/octet-stream"
        if (self.owner.ser_json_bytes if mode == SERIALIZATION else self.owner.val_json_bytes) == "base64":
            schema["contentEncoding"] = "base64"
        elif self.file:
            schema["format"] = "binary"
        return schema

    def bounded(self, cons: Constraints) -> Constraints:
        low, high = self.owner.str_min_length or None, self.owner.str_max_length
        return replace(
            cons,
            min_length=low if cons.min_length is None else cons.min_length,
            max_length=high if cons.max_length is None else cons.max_length,
        )

    def unsupported(self, message: str) -> CompileError:
        return error_at(self.at, Code.UNSUPPORTED_SYNTAX, message)

    def refer(self, name: str, mode: str) -> Json:
        if (name, mode) not in self.defs:
            self.defs[(name, mode)] = {}
            self.defs[(name, mode)].update(self.definition(name, mode))
        return {"$ref": f"{SENTINEL}{name}{SENTINEL}{mode}"}

    def definition(self, name: str, mode: str) -> Json:
        if name in self.named.enums:
            return self.enum_def(name)
        return self.record_def(name, mode) if name in self.named.records else self.model_def(name, mode)

    def referenced(self, schema: Json) -> Json:
        ref = schema.get("$ref")
        if not isinstance(ref, str) or not ref.startswith(SENTINEL):
            return {}
        _, name, mode = ref.split(SENTINEL)
        return self.defs.get((name, mode), {})

    def without_repeats(self, schema: Json) -> Json:
        known = self.referenced(schema)
        return {key: value for key, value in schema.items() if key not in known or known[key] != value}

    def model_of(self, name: str) -> Model:
        model = self.named.models.get(name)
        if model is None:
            raise self.unsupported(f"the OpenAPI document has no definition of `{name}`")
        return model

    def documented(self, text: str | None) -> Json:
        shown = inspect.cleandoc(text or "")
        shown = shown if self.pydantic else shown.split("\f")[0]
        return {"description": shown} if shown else {}

    def described(self, schema: Json, model: Model) -> None:
        schema["title"] = parametrized(model.name) if model.title is None else model.title
        schema.update(self.documented(model.doc))

    def root_def(self, model: Model, mode: str) -> Json:
        info = model.fields[0]
        plain = replace(info, title=None, description=None, examples=[], deprecated=False, schema_extra={})
        with self.within(model):
            schema = self.typed(plain, mode)
        self.described(schema, model)
        schema.update(mapping(jsonable(model.json_schema_extra)))
        kept = replace(info, description=None) if model.doc else info
        return self.annotate(schema, kept, {})

    def serialized_def(self, model: Model, mode: str) -> Json:
        assert model.serializer is not None
        return self.value_schema(model.serializer.type, model.serializer.returns, mode, Constraints())

    def model_properties(self, model: Model, mode: str) -> tuple[Json, list[str]]:
        with self.within(model):
            return self.properties_of(model, mode)

    def properties_of(self, model: Model, mode: str) -> tuple[Json, list[str]]:
        properties: Json = {}
        required: list[str] = []
        for info in model.fields:
            if mode == SERIALIZATION and info.exclude:
                continue
            key = info.shown_key if mode == SERIALIZATION else info.key
            properties[key] = self.without_repeats(self.property_schema(info, mode, key))
            if info.required:
                required.append(key)
        if mode == SERIALIZATION:
            for computed in model.computed:
                properties[computed.shown_key] = self.without_repeats(self.computed_schema(computed, mode))
                required.append(computed.shown_key)
        return properties, required

    def model_def(self, name: str, mode: str) -> Json:
        model = self.model_of(name)
        if model.root:
            return self.root_def(model, mode)
        if mode == SERIALIZATION and model.serializer is not None:
            return self.serialized_def(model, mode)
        properties, required = self.model_properties(model, mode)
        schema: Json = {"type": "object", "properties": properties}
        if required:
            schema["required"] = required
        self.described(schema, model)
        extras = {"allow": True, "forbid": False}
        if model.extra in extras:
            schema["additionalProperties"] = extras[model.extra]
        schema.update(mapping(jsonable(model.json_schema_extra)))
        return schema

    def enum_def(self, name: str) -> Json:
        shape = self.named.enums[name]
        values = list(shape.written)
        shown = self.documented(shape.doc)
        described = {} if shown.get("description") == PLAIN_ENUM else shown
        return {"title": name, **described, "enum": values, **json_type_of(values)}

    def record_def(self, name: str, mode: str) -> Json:
        shape = self.named.records[name]
        items: list[Json] = []
        for key, elem, default in zip(shape.type.names, shape.type.elems, shape.defaults, strict=True):
            item = self.value_schema(elem, None, mode, Constraints())
            if default is not None:
                item |= self.shown_default(self.literal(default))
            if needs_title(elem):
                item.setdefault("title", title_of(key))
            items.append(item)
        least = sum(default is None for default in shape.defaults)
        schema: Json = {"type": "array", "prefixItems": items, "maxItems": len(items)}
        return {**schema, "minItems": least} if least else schema

    def member_value(self, expr: ast.Attribute, enum: str) -> object:
        members = self.named.enums[enum].values
        if expr.attr not in members:
            raise error_at(expr, Code.UNSUPPORTED_SYNTAX, f"`{enum}` has no member `{expr.attr}`")
        return members[expr.attr]

    def literal(self, expr: ast.expr) -> object:
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name) and expr.value.id in self.named.enums:
            return self.member_value(expr, expr.value.id)
        try:
            return library_value(expr)
        except (ArithmeticError, ValueError, TypeError, SyntaxError, RecursionError) as e:
            raise error_at(expr, Code.UNSUPPORTED_SYNTAX, "the OpenAPI document shows only literal defaults") from e

    def shown_default(self, value: object) -> Json:
        try:
            return {"default": jsonable(value, self.owner.ser_json_bytes)}
        except UnicodeDecodeError:
            return {}

    def default_of(self, info: ModelField) -> Json:
        written = info.default if info.written is None else info.written
        return {} if written is None else self.shown_default(self.literal(written))

    def serialized_default(self, info: ModelField, serializer: Serialization) -> Json:
        if not serializer.inner or info.default is None:
            return {}
        if serializer.default is None:
            raise error_at(
                info.node,
                Code.UNSUPPORTED_SYNTAX,
                f"the schema shows the default of `{info.name}` as `PlainSerializer` writes it, and typethon cannot "
                "work that out when the program is compiled",
                help_only("make the serializer one `return` of literals, `str` methods and builtins over its value"),
            )
        return self.shown_default(serializer.default[0]) if serializer.default else {}

    def annotate(self, schema: Json, info: ModelField, default: Json) -> Json:
        if info.title is not None:
            schema["title"] = info.title
        if info.description is not None:
            schema["description"] = info.description
        if info.deprecated:
            schema["deprecated"] = True
        if info.examples:
            schema["examples"] = jsonable(info.examples)
        schema.update(default)
        schema.update({key: jsonable(value) for key, value in info.schema_extra.items()})
        return schema

    def typed(self, info: ModelField, mode: str) -> Json:
        with self.filed(info):
            return self.typed_in(info, mode)

    def typed_in(self, info: ModelField, mode: str) -> Json:
        self.at = info.node
        written = info.serializer if mode == SERIALIZATION else None
        if written is not None:
            return self.annotate(self.made_schema(written, mode), info, self.serialized_default(info, written))
        return self.annotate(self.written_schema(info, mode), info, self.default_of(info))

    def made_schema(self, made: Serialization | ComputedField, mode: str) -> Json:
        return self.value_schema(made.type, made.returns, mode, Constraints())

    def written_schema(self, info: ModelField, mode: str) -> Json:
        return self.value_schema(info.type, annotation_of(info.node), mode, info.constraints)

    def mention(self, info: ModelField, mode: str) -> None:
        self.at = info.node
        self.written_schema(info, self.shown_mode(info.type, mode))

    def property_schema(self, info: ModelField, mode: str, key: str) -> Json:
        schema = self.typed(info, mode)
        if "title" not in schema and needs_title(info.type):
            schema["title"] = title_of(key)
        return schema

    def computed_schema(self, computed: ComputedField, mode: str) -> Json:
        schema = self.made_schema(computed, mode)
        schema.update(without_none({"title": computed.title, "description": computed.description}))
        if "title" not in schema and needs_title(computed.type):
            schema["title"] = title_of(computed.shown_key)
        return {**schema, "readOnly": True}

    def computed_in(self, t: Type, seen: set[str]) -> bool:
        if isinstance(t, ClassT | DynT) and t.name in self.named.models and t.name not in seen:
            seen.add(t.name)
            model = self.named.models[t.name]
            return bool(model.computed) or any(self.computed_in(f.type, seen) for f in model.fields)
        return any(self.computed_in(part, seen) for part in components(t))

    def shown_mode(self, t: Type, mode: str) -> str:
        return mode if self.separate or self.computed_in(t, set()) else VALIDATION

    def field_schema(self, info: ModelField, mode: str, alias: str) -> Json:
        schema = self.typed(info, self.shown_mode(info.type, mode))
        if "$ref" not in schema:
            schema["title"] = info.title or alias.title().replace("_", " ")
        return schema

    def value_schema(self, t: Type, ann: ast.expr | None, mode: str, cons: Constraints) -> Json:
        values = literal_values(ann) or literal_members(t)
        if values is not None:
            return literal_schema(values)
        if isinstance(t, OptT):
            return union_of([self.value_schema(t.inner, optional_inner(ann), mode, cons), null()])
        if isinstance(t, UnionT):
            cons = cons.told(t)
            pairs = sorted(union_pairs(t, ann), key=lambda pair: cons.rank(pair[0]))
            members = [self.value_schema(m, a, mode, cons) for m, a in pairs]
            if cons.discriminator is None:
                return union_of(members)
            return self.tagged_schema([m for m, _ in pairs], members, cons.discriminator, mode)
        return self.plain_schema(t, ann, mode, cons)

    def tag_values(self, member: Type, key: str) -> list[str]:
        found = self.model_of(member.name).tag_values(key) if isinstance(member, ClassT) else None
        if found is None:
            raise self.unsupported(f"`{show(member)}` has no `Literal` field `{key}` to tell it from the other members")
        return found

    def tag_property(self, types: list[Type], name: str, mode: str) -> str | None:
        found = [self.model_of(member.name).tag(name) for member in types if isinstance(member, ClassT)]
        tags = [tag for tag in found if tag is not None]
        if all(tag.key == name for tag in tags):
            return name
        shown = {tag.shown_key if mode == SERIALIZATION else tag.key for tag in tags}
        return next((key for key in (name, tags[0].key) if shown == {key}), None)

    def tagged_schema(self, types: list[Type], members: list[Json], key: str, mode: str) -> Json:
        mapping: Json = {}
        for member, schema in zip(types, members, strict=True):
            for tag in self.tag_values(member, key):
                mapping[tag] = schema.get("$ref")
        shown = self.tag_property(types, key, mode)
        told = {} if shown is None else {"discriminator": {"propertyName": shown, "mapping": mapping}}
        return {"oneOf": members, **told}

    def plain_schema(self, t: Type, ann: ast.expr | None, mode: str, cons: Constraints) -> Json:
        if isinstance(t, ListT | SetT):
            return self.array_schema(t, ann, mode, cons)
        if isinstance(t, DictT):
            return self.object_schema(t, ann, mode, cons)
        if isinstance(t, TupleT) and not isinstance(t, NamedT):
            return self.tuple_schema(t, ann, mode)
        return self.leaf_schema(t, mode, cons)

    def array_schema(self, t: ListT | SetT, ann: ast.expr | None, mode: str, cons: Constraints) -> Json:
        schema: Json = {"type": "array"}
        if isinstance(t, SetT):
            schema["uniqueItems"] = True
        schema["items"] = self.value_schema(t.elem, arg_at(ann, 0), mode, Constraints())
        schema.update(sized(cons, "minItems", "maxItems"))
        return schema

    def object_schema(self, t: DictT, ann: ast.expr | None, mode: str, cons: Constraints) -> Json:
        keys = self.value_schema(t.key, arg_at(ann, 0), mode, Constraints())
        values = self.value_schema(t.value, arg_at(ann, 1), mode, Constraints())
        values.pop("title", None)
        pattern = None if "$ref" in keys else keys.pop("pattern", None)
        schema: Json = {"type": "object"}
        if pattern is None:
            schema["additionalProperties"] = values or True
        else:
            schema["patternProperties"] = {str(pattern): values}
        if "$ref" in keys or (keys.get("type") == "string" and len(keys) > 1):
            schema["propertyNames"] = {key: value for key, value in keys.items() if key != "type"}
        schema.update(sized(cons, "minProperties", "maxProperties"))
        return schema

    def tuple_schema(self, t: TupleT, ann: ast.expr | None, mode: str) -> Json:
        items = [self.value_schema(e, arg_at(ann, i), mode, Constraints()) for i, e in enumerate(t.elems)]
        schema: Json = {"type": "array"}
        if items:
            schema["prefixItems"] = items
        return {**schema, "minItems": len(items), "maxItems": len(items)}

    def primitive_schema(self, t: Prim, mode: str, cons: Constraints) -> Json | None:
        if isinstance(t, NewT) and t.twin is not None and t.twin.module == "pathlib":
            return {**string_schema(cons), "format": "path"}
        if t == BYTES:
            return self.bytes_schema(mode, cons)
        return scalar_schema(t, self.bounded(cons) if t.name == "str" else cons)

    def leaf_schema(self, t: Type, mode: str, cons: Constraints) -> Json:
        name = leaf_name(t)
        if isinstance(t, EnumT) or is_record(t):
            return self.refer(t.name, mode)
        found = self.primitive_schema(t, mode, cons) if isinstance(t, Prim) else None
        if found is not None:
            return found
        if name in FIXED or name == "Decimal":
            return {**FIXED[name], **sized(cons, *LENGTHS)} if name in FIXED else decimal_schema(mode, cons)
        if isinstance(t, ClassT) and is_url(t):
            return url_schema(t)
        if name in FORMATS:
            media = {"contentMediaType": "application/octet-stream"} if FORMATS[name] == "binary" else {}
            return {**string_schema(cons), "format": FORMATS[name], **media}
        if is_model_ref(t) and not isinstance(t, ParamT):
            assert isinstance(t, ClassT | DynT)
            return self.refer(t.name, mode)
        raise self.unsupported(f"the OpenAPI document cannot describe the type `{show(t)}`")

    def final_names(self, split: set[str]) -> dict[tuple[str, str], str]:
        return {key: final_name(key, split) for key in self.defs}

    def split_models(self) -> set[str]:
        both = sorted({name for name, mode in self.defs if mode == VALIDATION and (name, SERIALIZATION) in self.defs})
        split: set[str] = set()
        while True:
            names = self.final_names(split)
            differ = {
                name
                for name in both
                if resolved(self.defs[(name, VALIDATION)], names) != resolved(self.defs[(name, SERIALIZATION)], names)
            }
            if differ <= split:
                return split
            split |= differ

    def finish(self, document: Json) -> tuple[Json, Json]:
        split = self.split_models()
        names = self.final_names(split)
        definitions = {names[key]: sorted_like_pydantic(resolved(schema, names)) for key, schema in self.defs.items()}
        return mapping(resolved(document, names)), mapping(definitions)
