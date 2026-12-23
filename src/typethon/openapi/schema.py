import ast
import inspect
import re
from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at
from typethon.middle.program import Program
from typethon.middle.types import (
    BYTES,
    JSONV,
    ClassT,
    DictT,
    DynT,
    EnumT,
    FormatT,
    ListT,
    NamedT,
    OptT,
    ParamT,
    Prim,
    SetT,
    TupleT,
    Type,
    UnionT,
    components,
    show,
    temporal,
    without_none,
)
from typethon.middle.url_types import is_url, rule_of
from typethon.middle.web_model import ComputedField, Constraints, Model, ModelField
from typethon.syntax.annotation_parts import name_of, present_members, subscript_args, unannotated
from typethon.syntax.astutil import call_args, tree_text

Json = dict[str, object]

VALIDATION = "validation"
SERIALIZATION = "serialization"
REF_PREFIX = "#/components/schemas/"
SENTINEL = "\0"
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
    "SecretStr": {"type": "string", "format": "password", "writeOnly": True},
    "NameEmail": {"type": "string", "format": "name-email"},
}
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


def title_of(name: str) -> str:
    return name.title().replace("_", " ").strip()


def leaf_name(t: Type) -> str:
    return t.name.rsplit(".", 1)[-1] if isinstance(t, Prim | ClassT | DynT | EnumT) or temporal(t) else ""


def described(schema: Json, model: Model) -> Json:
    schema["title"] = model.name
    if model.doc:
        schema["description"] = inspect.cleandoc(model.doc).split("\f")[0]
    return schema


def is_model_ref(t: Type) -> bool:
    if not isinstance(t, ClassT | DynT) or t == JSONV or is_url(t):
        return False
    return leaf_name(t) not in (*FORMATS, *FIXED, "Decimal")


def needs_title(t: Type) -> bool:
    if isinstance(t, OptT):
        return needs_title(t.inner)
    return not isinstance(t, EnumT) and not is_model_ref(t)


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


def jsonable(value: object) -> object:
    if isinstance(value, date | time | timedelta | Decimal | UUID):
        return library_text(value)
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, set | frozenset):
        return jsonable(sorted(value, key=repr) if len(value) > 1 else list(value))
    if isinstance(value, list | tuple):
        return [jsonable(item) for item in value]
    return value


def args_of(ann: ast.expr | None) -> list[ast.expr]:
    ann = unannotated(ann)
    return subscript_args(ann) if isinstance(ann, ast.Subscript) else []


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
    return [(m, None) for m in t.members]


def literal_values(ann: ast.expr | None) -> list[object] | None:
    ann = unannotated(ann)
    if not (isinstance(ann, ast.Subscript) and name_of(ann.value) == "Literal"):
        return None
    try:
        return [ast.literal_eval(item) for item in subscript_args(ann)]
    except ValueError:
        return None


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


def present_limits(pairs: Iterable[tuple[str, int | float | None]]) -> Json:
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
    schema: Json = {"type": "string", **sized(cons, "minLength", "maxLength")}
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
        return normalize_name(name)
    return f"{normalize_name(name)}-{'Input' if mode == VALIDATION else 'Output'}"


def enum_member(stmt: ast.stmt) -> tuple[str, ast.expr] | None:
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
        return None
    target = stmt.targets[0]
    if isinstance(target, ast.Name) and not target.id.startswith("_"):
        return target.id, stmt.value
    return None


def named_models(prog: Program) -> dict[str, Model]:
    return dict(prog.models) | {name: Model(name, [], e.node) for name, e in prog.enums.items()}


@dataclass
class SchemaBook:
    models: dict[str, Model]
    defs: dict[tuple[str, str], Json] = field(default_factory=dict)
    at: ast.AST = field(default_factory=ast.Pass)
    separate: bool = True
    encoding: str = "utf8"
    file: bool = False

    @contextmanager
    def encoded(self, model: Model, mode: str) -> Generator[None]:
        kept, self.encoding = self.encoding, model.ser_json_bytes if mode == SERIALIZATION else model.val_json_bytes
        try:
            yield
        finally:
            self.encoding = kept

    @contextmanager
    def filed(self, info: ModelField) -> Generator[None]:
        kept, self.file = self.file, info.file
        try:
            yield
        finally:
            self.file = kept

    def bytes_schema(self, cons: Constraints) -> Json:
        schema: Json = {**string_schema(cons), "contentMediaType": "application/octet-stream"}
        if self.encoding == "base64":
            schema["contentEncoding"] = "base64"
        elif self.file:
            schema["format"] = "binary"
        return schema

    def unsupported(self, message: str) -> CompileError:
        return error_at(self.at, Code.UNSUPPORTED_SYNTAX, message)

    def refer(self, name: str, mode: str, enum: bool) -> Json:
        if (name, mode) not in self.defs:
            self.defs[(name, mode)] = {}
            self.defs[(name, mode)].update(self.enum_def(name) if enum else self.model_def(name, mode))
        return {"$ref": f"{SENTINEL}{name}{SENTINEL}{mode}"}

    def model_of(self, name: str) -> Model:
        model = self.models.get(name)
        if model is None:
            raise self.unsupported(f"the OpenAPI document has no definition of `{name}`")
        return model

    def root_def(self, model: Model, mode: str) -> Json:
        with self.encoded(model, mode):
            schema = self.typed(model.fields[0], mode)
        return described(schema, model)

    def serialized_def(self, model: Model, mode: str) -> Json:
        assert model.serializer is not None
        return self.value_schema(model.serializer.type, model.serializer.returns, mode, Constraints())

    def model_properties(self, model: Model, mode: str) -> tuple[Json, list[str]]:
        with self.encoded(model, mode):
            return self.properties_of(model, mode)

    def properties_of(self, model: Model, mode: str) -> tuple[Json, list[str]]:
        properties: Json = {}
        required: list[str] = []
        for info in model.fields:
            if mode == SERIALIZATION and info.exclude:
                continue
            key = info.shown_key if mode == SERIALIZATION else info.key
            properties[key] = self.property_schema(info, mode, key)
            if info.required:
                required.append(key)
        if mode == SERIALIZATION:
            for computed in model.computed:
                properties[computed.shown_key] = self.computed_schema(computed, mode)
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
        described(schema, model)
        extras = {"allow": True, "forbid": False}
        if model.extra in extras:
            schema["additionalProperties"] = extras[model.extra]
        schema.update(mapping(jsonable(model.json_schema_extra)))
        return schema

    def enum_members(self, name: str) -> dict[str, object]:
        members: dict[str, object] = {}
        for stmt in self.model_of(name).node.body:
            found = enum_member(stmt)
            if found is not None:
                members[found[0]] = self.literal(found[1])
        return members

    def enum_def(self, name: str) -> Json:
        node = self.model_of(name).node
        schema: Json = {"title": name}
        doc = ast.get_docstring(node)
        if doc:
            schema["description"] = doc.split("\f")[0]
        values = list(self.enum_members(name).values())
        schema["enum"] = values
        schema.update(json_type_of(values))
        return schema

    def member_value(self, expr: ast.Attribute, enum: str) -> object:
        members = self.enum_members(enum)
        if expr.attr not in members:
            raise error_at(expr, Code.UNSUPPORTED_SYNTAX, f"`{enum}` has no member `{expr.attr}`")
        return members[expr.attr]

    def literal(self, expr: ast.expr) -> object:
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name) and expr.value.id in self.models:
            return self.member_value(expr, expr.value.id)
        try:
            return jsonable(library_value(expr))
        except (ArithmeticError, ValueError, TypeError, SyntaxError, RecursionError) as e:
            raise error_at(expr, Code.UNSUPPORTED_SYNTAX, "the OpenAPI document shows only literal defaults") from e

    def annotate(self, schema: Json, info: ModelField, defaulted: bool = True) -> Json:
        if info.title is not None:
            schema["title"] = info.title
        if info.description is not None:
            schema["description"] = info.description
        if info.deprecated:
            schema["deprecated"] = True
        if info.examples:
            schema["examples"] = jsonable(info.examples)
        if info.default is not None and defaulted:
            schema["default"] = self.literal(info.default)
        schema.update({key: jsonable(value) for key, value in info.schema_extra.items()})
        return schema

    def typed(self, info: ModelField, mode: str) -> Json:
        with self.filed(info):
            return self.typed_in(info, mode)

    def typed_in(self, info: ModelField, mode: str) -> Json:
        self.at = info.node
        written = info.serializer if mode == SERIALIZATION else None
        if written is not None:
            return self.annotate(self.value_schema(written.type, written.returns, mode, Constraints()), info, False)
        ann = annotation_of(info.node)
        return self.annotate(self.value_schema(info.type, ann, mode, info.constraints), info)

    def property_schema(self, info: ModelField, mode: str, key: str) -> Json:
        schema = self.typed(info, mode)
        if "title" not in schema and needs_title(info.type):
            schema["title"] = title_of(key)
        return schema

    def computed_schema(self, computed: ComputedField, mode: str) -> Json:
        schema = self.value_schema(computed.type, computed.returns, mode, Constraints())
        schema.update(without_none({"title": computed.title, "description": computed.description}))
        if "title" not in schema and needs_title(computed.type):
            schema["title"] = title_of(computed.shown_key)
        return {**schema, "readOnly": True}

    def computed_in(self, t: Type, seen: set[str]) -> bool:
        if isinstance(t, ClassT | DynT) and t.name in self.models and t.name not in seen:
            seen.add(t.name)
            model = self.models[t.name]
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
        values = literal_values(ann)
        if values is not None:
            return literal_schema(values)
        if isinstance(t, OptT):
            return union_of([self.value_schema(t.inner, optional_inner(ann), mode, cons), null()])
        if isinstance(t, UnionT):
            pairs = sorted(union_pairs(t, ann), key=lambda pair: cons.rank(pair[0]))
            members = [self.value_schema(m, a, mode, cons) for m, a in pairs]
            if cons.discriminator is None:
                return union_of(members)
            return self.tagged_schema([m for m, _ in pairs], members, cons.discriminator)
        return self.plain_schema(t, ann, mode, cons)

    def tag_values(self, member: Type, key: str) -> list[str]:
        found = self.model_of(member.name).tag_values(key) if isinstance(member, ClassT) else None
        if found is None:
            raise self.unsupported(f"`{show(member)}` has no `Literal` field `{key}` to tell it from the other members")
        return found

    def tagged_schema(self, types: list[Type], members: list[Json], key: str) -> Json:
        mapping: Json = {}
        for member, schema in zip(types, members, strict=True):
            for tag in self.tag_values(member, key):
                mapping[tag] = schema.get("$ref")
        return {"oneOf": members, "discriminator": {"propertyName": key, "mapping": mapping}}

    def plain_schema(self, t: Type, ann: ast.expr | None, mode: str, cons: Constraints) -> Json:
        if isinstance(t, ListT | SetT):
            return self.array_schema(t, ann, mode, cons)
        if isinstance(t, DictT):
            return self.object_schema(t, ann, mode, cons)
        if isinstance(t, TupleT) and not temporal(t):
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
        schema: Json = {"type": "object", "additionalProperties": values or True}
        if "$ref" in keys:
            schema["propertyNames"] = keys
        schema.update(sized(cons, "minProperties", "maxProperties"))
        return schema

    def tuple_schema(self, t: TupleT, ann: ast.expr | None, mode: str) -> Json:
        items = [self.value_schema(e, arg_at(ann, i), mode, Constraints()) for i, e in enumerate(t.elems)]
        if isinstance(t, NamedT):
            for item, name, elem in zip(items, t.names, t.elems, strict=True):
                if "title" not in item and needs_title(elem):
                    item["title"] = title_of(name)
        schema: Json = {"type": "array"}
        if items:
            schema["prefixItems"] = items
        return {**schema, "minItems": len(items), "maxItems": len(items)}

    def leaf_schema(self, t: Type, mode: str, cons: Constraints) -> Json:
        name = leaf_name(t)
        if isinstance(t, EnumT):
            return self.refer(t.name, mode, True)
        found = self.bytes_schema(cons) if t == BYTES else scalar_schema(t, cons) if isinstance(t, Prim) else None
        if found is not None:
            return found
        if name in FIXED or name == "Decimal":
            return dict(FIXED[name]) if name in FIXED else decimal_schema(mode, cons)
        if isinstance(t, ClassT) and is_url(t):
            return url_schema(t)
        if name in FORMATS:
            media = {"contentMediaType": "application/octet-stream"} if FORMATS[name] == "binary" else {}
            return {**string_schema(cons), "format": FORMATS[name], **media}
        if is_model_ref(t) and not isinstance(t, ParamT):
            assert isinstance(t, ClassT | DynT)
            return self.refer(t.name, mode, False)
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
