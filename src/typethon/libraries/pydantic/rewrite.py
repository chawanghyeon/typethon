import ast
import inspect
import re
from collections.abc import Callable, Collection, Container, Mapping
from dataclasses import dataclass, field, replace
from functools import partial
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.json.crossing import flag_masks, flag_words
from typethon.libraries.pydantic.aliases import refuse_elsewhere, refuse_unread, take_aliases
from typethon.libraries.pydantic.annotated import annotated_hooks, changed_text_settings, keep_value
from typethon.libraries.pydantic.calls import RAW, FieldKeys, named_positionals, positional, raw_construct, schema_call
from typethon.libraries.pydantic.classes import check_types, keyed_field, plain_classes
from typethon.libraries.pydantic.computed import computed_decl
from typethon.libraries.pydantic.details import attach_details, mark_detailed
from typethon.libraries.pydantic.dump_specs import DumpSpec
from typethon.libraries.pydantic.extra import (
    EXTRA_ATTRIBUTE,
    EXTRA_FIELD,
    allows,
    check_extra,
    extra_declaration,
    split_extras,
)
from typethon.libraries.pydantic.fields import (
    ALIAS_GENERATORS,
    ALWAYS,
    DATACLASS_MODEL,
    POST_INIT,
    READY,
    REPLACED,
    V1,
    ComputedDecl,
    Config,
    FieldDecl,
    ModelDecl,
    ModelKinds,
    SerializerDecl,
    Validator,
    apply_config,
    config_items,
    core_of,
    is_v1,
    parse_field,
    parse_private,
    served_by,
    take_failed_settings,
    with_aliases,
    with_defaults_checked,
)
from typethon.libraries.pydantic.generics import (
    generic_names,
    inherited_fields,
    model_bases,
    open_bounds,
    type_variables,
)
from typethon.libraries.pydantic.given import refuse_models
from typethon.libraries.pydantic.held_defaults import hold_defaults, known_names
from typethon.libraries.pydantic.info import rewrite_info
from typethon.libraries.pydantic.raw import (
    HOOK,
    any_method,
    before_methods,
    check_before,
    check_before_models,
    check_input,
    check_order,
    check_tagged,
    default_argument,
    field_argument,
    takes_any,
    through_json,
)
from typethon.libraries.pydantic.scan import Scan, copies_model, keyword_methods, update_pairs, updated_with
from typethon.libraries.pydantic.source import (
    FILL_FIELD,
    FILL_GIVEN,
    GIVEN,
    SET_FIELD,
    extra_updates,
    init_function,
    key_keywords,
    method_functions,
    needs_given,
    number_patterns,
    order_keywords,
    parsed,
    setter_functions,
    validated,
)
from typethon.libraries.pydantic.specs import takes_spec, with_spec
from typethon.libraries.pydantic.support import (
    add_secret,
    add_support,
    drop_annotated,
    support_anchor,
)
from typethon.libraries.pydantic.type_adapters import Adapter, replace_adapters, rewrite_calls, take_adapters
from typethon.libraries.pydantic.types import CONSTRAINED, Unconstrained
from typethon.libraries.pydantic.v1_methods import v1_methods
from typethon.libraries.re.regex_compile import Regex
from typethon.syntax.annotation_parts import generic_name, generic_params, named_base, subscripts, union_parts
from typethon.syntax.astutil import placed, relocated
from typethon.syntax.calls import keyword_items
from typethon.syntax.declarations import classes_in, field_name
from typethon.syntax.expressions import int_literal, named, string_literal
from typethon.syntax.made_names import hidden
from typethon.syntax.names import is_dunder
from typethon.syntax.new_nodes import called_method, loaded
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import constant, is_field, members, methods_of
from typethon.validate.imports import renamed_import

Checked = TypeVar("Checked")
SUPPORTED = (
    "AliasChoices",
    "BaseModel",
    "ConfigDict",
    "Field",
    "PrivateAttr",
    "RootModel",
    "SecretStr",
    "StringConstraints",
    "TypeAdapter",
    "AfterValidator",
    "BeforeValidator",
    "PlainSerializer",
    "ValidationError",
    "ValidationInfo",
    "computed_field",
    "field_serializer",
    "field_validator",
    "model_serializer",
    "model_validator",
    *CONSTRAINED,
)
GIVEN_FIELDS = "given fields"
DECORATORS = ("field_validator", "model_validator", "computed_field", "field_serializer", "model_serializer")
WHEN_USED = ("always", "json")
ENUM_BASES = ("Enum", "IntEnum", "StrEnum")
DIVERGES = ("set", "frozenset", "tuple", "Tuple", "bytes", "datetime", "date", "time", "timedelta", "Decimal", "UUID")
JSON_METHODS = (
    "model_dump",
    "dict",
    "parse_raw",
    "model_validate",
    FILL_GIVEN,
    "model_json_schema",
    "sqlmodel_update",
)
MODEL_MODES = ("before", "after")
DISK = "looks at the disk when the value is read, so whether a model is valid would depend on the machine"
STRICT = "reads only a value of exactly that type, where typethon reads JSON text with pydantic's lax conversions"
CONVERTED = "converts the text it reads into another value, which typethon does not carry; write the field as `str`"
UNSEEN = "has rules that typethon does not carry yet"
REASONS = {
    **dict.fromkeys(("FilePath", "DirectoryPath", "NewPath"), DISK),
    "ImportString": "imports a Python object by its dotted name, and a compiled program has no module loader",
    "Color": "reads CSS color names and notations by rules typethon does not carry",
    "PaymentCardNumber": "checks the brand, length and Luhn sum of a card number by rules typethon does not carry",
    **dict.fromkeys(("Strict", "StrictInt", "StrictFloat", "StrictStr", "StrictBool", "StrictBytes"), STRICT),
    "AllowInfNan": "lets a `float` keep `inf` and `nan`, which typethon's `float` fields do not take apart",
    "FiniteFloat": "refuses `inf` and `nan` in a `float`, which typethon's `float` fields do not take apart",
    **dict.fromkeys(("Json", "Base64Bytes", "Base64Str", "Base64UrlBytes", "Base64UrlStr"), CONVERTED),
    **dict.fromkeys(("ByteSize", "PastDate", "FutureDate", "PastDatetime", "FutureDatetime"), UNSEEN),
    **dict.fromkeys(("conbytes",), UNSEEN),
    "SerializationInfo": "gives a serializer the dump options, which a typed serializer does not take",
    "InstanceOf": "tests the class of a value without reading it, which a typed field never needs",
    "SkipValidation": "keeps a value unchecked, which a typed field never holds",
    "WrapSerializer": "runs a handler around the default writer, which typethon has no value for",
    "WrapValidator": "runs a handler around the default checks and merges their errors, which typethon does not do",
}
MOVED = {"BaseSettings": "moved to `pydantic_settings`, as `from pydantic_settings import BaseSettings`"}
REJECTED = {
    "model_rebuild": "has nothing to rebuild; typethon resolves every annotation when it compiles",
    "parse_obj": "is `model_validate` of a model; write `Item.model_validate(data)` with the class",
}


@dataclass
class Models:
    decls: dict[str, ModelDecl] = field(default_factory=dict)
    drops_defaults: bool = False
    uses_json: bool = False
    specs: list[DumpSpec] = field(default_factory=list)
    patterns: list[Regex] = field(default_factory=list)


@dataclass
class Body:
    fields: list[ast.AnnAssign] = field(default_factory=list)
    privates: list[ast.AnnAssign] = field(default_factory=list)
    methods: list[ast.FunctionDef] = field(default_factory=list)
    settings: dict[str, ast.expr] = field(default_factory=dict)
    doc: str | None = None


def pydantic_import(node: ast.stmt, modules: Container[str]) -> bool:
    if isinstance(node, ast.ImportFrom):
        return (node.module or "").split(".")[0] in modules
    return isinstance(node, ast.Import) and any(a.name.split(".")[0] in modules for a in node.names)


def checked_import(node: ast.ImportFrom, alias: ast.alias, kinds: ModelKinds) -> None:
    modules: dict[str, tuple[str, ...]] = {"pydantic": SUPPORTED, "pydantic.alias_generators": ALIAS_GENERATORS}
    modules |= {kind.module: kind.provides for kind in kinds.added}
    allowed = modules.get(node.module or "", ())
    if alias.asname is not None:
        raise renamed_import(node, alias)
    if alias.name not in allowed:
        if alias.name in MOVED and node.module == "pydantic":
            raise error_at(node, Code.UNRESOLVED_IMPORT, f"`pydantic.{alias.name}` {MOVED[alias.name]}")
        if alias.name in REASONS and node.module == "pydantic":
            message = f"typethon has no `pydantic.{alias.name}`, which {REASONS[alias.name]}"
            raise error_at(
                node,
                Code.UNRESOLVED_IMPORT,
                message,
                help_only("write the field with its plain type and check the rule in a `field_validator`"),
            )
        provided = ", ".join(f"`{name}`" for name in allowed) or "nothing"
        message = f"typethon has no `{node.module}.{alias.name}`; it provides {provided} from there"
        raise error_at(node, Code.UNRESOLVED_IMPORT, message)


def take_imports(tree: ast.Module, errors: Diagnostics, kinds: ModelKinds) -> set[str]:
    found: set[str] = set()
    for node in [n for n in tree.body if pydantic_import(n, kinds.modules)]:
        tree.body.remove(node)
        with errors.within():
            if not isinstance(node, ast.ImportFrom):
                message = "pydantic is imported by name, as `from pydantic import BaseModel`"
                raise error_at(node, Code.INVALID_IMPORT, message)
        for alias in node.names if isinstance(node, ast.ImportFrom) else []:
            found.add(alias.name)
            with errors.within():
                assert isinstance(node, ast.ImportFrom)
                checked_import(node, alias, kinds)
    return found


def model_base(node: ast.ClassDef, decls: Container[str], roots: Container[str]) -> ast.expr | None:
    known = [(b, name) for b in node.bases if (name := named_base(b)) is not None]
    return next((b for b, name in known if name in roots or name in decls), None)


def pydantic_decorator(deco: ast.expr) -> tuple[str, ast.Call | None] | None:
    call = deco if isinstance(deco, ast.Call) else None
    target = deco.func if isinstance(deco, ast.Call) else deco
    if isinstance(target, ast.Name) and target.id in DECORATORS:
        return target.id, call
    return None


def class_settings(node: ast.ClassDef) -> dict[str, ast.expr]:
    items = keyword_items(node.keywords)
    if items is None:
        raise error_at(
            node, Code.UNSUPPORTED_SYNTAX, 'a model takes settings by keyword, as `class M(BaseModel, extra="forbid")`'
        )
    return items


def is_private(item: ast.AnnAssign) -> bool:
    name = field_name(item)
    if is_dunder(name):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"`{name}` is not a field of a model")
    return name.startswith("_") or hidden(name)


def read_body(node: ast.ClassDef, makers: Container[str]) -> Body:
    body = Body()
    for i, item in enumerate(node.body):
        if isinstance(item, ast.Pass):
            continue
        if (
            i == 0
            and isinstance(item, ast.Expr)
            and isinstance(item.value, ast.Constant)
            and isinstance(item.value.value, str)
        ):
            body.doc = inspect.cleandoc(item.value.value)
        elif isinstance(item, ast.FunctionDef):
            body.methods.append(item)
        elif (config := constant(item)) is not None and config[0] == "model_config":
            body.settings |= config_items(config[1].value, makers)
        elif is_field(item):
            (body.privates if is_private(item) else body.fields).append(item)
        else:
            raise error_at(
                item, Code.INVALID_CLASS_DEFINITION, "a model body holds `model_config`, fields, validators and methods"
            )
    return body


def validator_mode(call: ast.Call) -> str:
    mode = "after"
    for kw in call.keywords:
        if kw.arg == "mode":
            mode = string_literal(kw.value) or ""
        elif kw.arg != "check_fields":
            raise error_at(
                kw.value, Code.UNSUPPORTED_SYNTAX, f"`field_validator` takes `mode`; `{kw.arg}` is not supported"
            )
    if mode not in MODEL_MODES:
        message = f"a `{mode}` validator gets the raw input, of any type, which typethon cannot name"
        raise error_at(call, Code.UNSUPPORTED_SYNTAX, message, help_only("write a `before` or an `after` validator"))
    return mode


def only_classmethod(item: ast.FunctionDef) -> None:
    others = [d for d in item.decorator_list if pydantic_decorator(d) is None and not named(d, ("classmethod",))]
    if others:
        raise error_at(others[0], Code.UNSUPPORTED_SYNTAX, "a validator takes `@classmethod` and no other decorator")
    item.decorator_list = [relocated(ast.Name("classmethod", ast.Load()), item)]


def named_fields(call: ast.Call, fields: Container[str], what: str) -> list[str]:
    names: list[str] = []
    for arg in call.args:
        text = string_literal(arg)
        if text is None or text not in fields:
            raise error_at(arg, Code.INVALID_ARGUMENTS, f"`{what}` names fields the model declares")
        names.append(text)
    return names


def names_every(call: ast.Call) -> bool:
    return len(call.args) == 1 and string_literal(call.args[0]) == "*"


def validator_targets(call: ast.Call, fields: Collection[str]) -> list[str]:
    return list(fields) if names_every(call) else named_fields(call, fields, "field_validator")


def with_every(parent: ModelDecl | None, fields: dict[str, FieldDecl], own: Container[str]) -> ModelDecl | None:
    if parent is None:
        return None
    for v in parent.validators:
        if v.every and v.mode == "before" and not v.raw and v.node.name not in own:
            check_input(v.node, v.node.args.args[1], list(fields.values()))
    validators = [replace(v, fields=tuple(fields)) if v.every else v for v in parent.validators]
    return replace(parent, validators=validators)


def read_validator(item: ast.FunctionDef, call: ast.Call | None, fields: Mapping[str, FieldDecl]) -> Validator:
    if call is None or not call.args:
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            '`field_validator` names the fields it checks, as `@field_validator("name")`',
        )
    names = validator_targets(call, fields)
    mode = validator_mode(call)
    a = item.args
    if len(a.args) < 2 or len(a.args) > 3 or a.vararg or a.kwonlyargs or a.kwarg or a.defaults:
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, "a validator takes `cls`, the value and `info`")
    value = a.args[1].annotation
    raw = mode == "before" and takes_any(value)
    only_classmethod(item)
    if mode == "before" and not raw:
        check_input(item, a.args[1], [fields[name] for name in names])
    keep_value(item, value)
    reads = rewrite_info(item, names, fields)
    if len(a.args) == 3 and reads is None:
        raise error_at(
            a.args[2], Code.INVALID_CLASS_DEFINITION, "the third parameter of a validator is `info: ValidationInfo`"
        )
    wrapper = any_method(item) if raw else None
    name = item.name if wrapper is None else wrapper.name
    return Validator(name, tuple(names), mode, item, *(reads or ((), False)), raw, wrapper, every=names_every(call))


class ReturnSelf(Transformer):
    def visit_Return(self, node: ast.Return) -> ast.Return:
        if node.value is not None and not named(node.value, ("self",)):
            raise error_at(node, Code.INVALID_RETURN_TYPE, "a model validator returns `self`")
        node.value = None
        return node


def read_model_validator(item: ast.FunctionDef, call: ast.Call | None, found: "Methods") -> None:
    mode = next((string_literal(kw.value) for kw in call.keywords if kw.arg == "mode"), None) if call else None
    if mode not in MODEL_MODES:
        message = "a `model_validator` runs `before` or `after` the fields are read; `wrap` calls a handler of pydantic"
        fix = help_only('write `@model_validator(mode="before")` or `@model_validator(mode="after")`')
        raise error_at(call or item, Code.UNSUPPORTED_SYNTAX, message, fix)
    if mode == "before":
        check_before(item)
        only_classmethod(item)
        keep_value(item, item.args.args[1].annotation)
        found.before.append(item)
        return
    found.models.append(item)
    if len(item.args.args) != 1 or item.args.args[0].arg != "self" or len(item.decorator_list) != 1:
        raise error_at(
            item, Code.INVALID_CLASS_DEFINITION, "an `after` model validator is a method that takes only `self`"
        )
    item.args.args[0].annotation = relocated(ast.parse("inout[Self]", mode="eval").body, item)
    item.returns = relocated(ast.Constant(None), item)
    item.decorator_list = []
    ReturnSelf().visit(item)


def serializer_options(call: ast.Call | None, name: str) -> bool:
    json_only = False
    for kw in call.keywords if call is not None else []:
        text = string_literal(kw.value)
        if kw.arg == "mode" and text == "plain":
            continue
        if kw.arg == "when_used" and text in WHEN_USED:
            json_only = text == "json"
            continue
        if kw.arg == "mode":
            message = f"`{name}` is in `plain` mode; a `wrap` serializer calls a handler that typethon cannot name"
        elif kw.arg == "when_used":
            message = f'`when_used` of `{name}` is "always" or "json"'
        else:
            message = f"`{name}` takes `mode` and `when_used`; write the return type as the annotation of the method"
        raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, message)
    return json_only


def other_decorators(item: ast.FunctionDef) -> list[ast.expr]:
    return [d for d in item.decorator_list if pydantic_decorator(d) is None]


def serializer_shape(item: ast.FunctionDef, params: int, name: str) -> None:
    a = item.args
    wanted = "`self`" if params == 1 else "`self` and the value"
    if len(a.args) == params + 1 and not (a.vararg or a.kwonlyargs or a.kwarg or a.defaults):
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            f"a `{name}` method takes {wanted}; typethon has no `SerializationInfo`",
        )
    if len(a.args) != params or a.args[0].arg != "self" or a.vararg or a.kwonlyargs or a.kwarg or a.defaults:
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"a `{name}` method takes {wanted}")
    if item.returns is None:
        message = f"a `{name}` method writes its return type, which is the type of the value in the OpenAPI schema"
        raise error_at(item, Code.INVALID_RETURN_TYPE, message)
    others = other_decorators(item)
    if others:
        raise error_at(others[0], Code.UNSUPPORTED_SYNTAX, f"a `{name}` method takes no other decorator")
    item.decorator_list = []


def read_field_serializer(item: ast.FunctionDef, call: ast.Call | None, fields: Container[str]) -> list[SerializerDecl]:
    if call is None or not call.args:
        message = '`field_serializer` names the fields it writes, as `@field_serializer("name")`'
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, message)
    names = named_fields(call, fields, "field_serializer")
    json_only = serializer_options(call, "field_serializer")
    serializer_shape(item, 2, "field_serializer")
    keep_value(item, item.args.args[1].annotation)
    return [SerializerDecl(item.name, name, json_only, item) for name in names]


def read_model_serializer(item: ast.FunctionDef, call: ast.Call | None) -> SerializerDecl:
    if call is not None and call.args:
        raise error_at(call.args[0], Code.INVALID_ARGUMENTS, "`model_serializer` takes keywords only")
    json_only = serializer_options(call, "model_serializer")
    serializer_shape(item, 1, "model_serializer")
    return SerializerDecl(item.name, "", json_only, item)


def read_computed(item: ast.FunctionDef, call: ast.Call | None) -> ComputedDecl:
    made = computed_decl(item, call)
    rest = other_decorators(item)
    if len(rest) != 1 or not named(rest[0], ("property",)):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, "`@computed_field` goes above `@property`")
    item.decorator_list = rest
    return made


@dataclass
class Methods:
    validators: list[Validator] = field(default_factory=list)
    models: list[ast.FunctionDef] = field(default_factory=list)
    before: list[ast.FunctionDef] = field(default_factory=list)
    computed: list[ComputedDecl] = field(default_factory=list)
    serializers: list[SerializerDecl] = field(default_factory=list)
    whole: list[SerializerDecl] = field(default_factory=list)


def classify(methods: list[ast.FunctionDef], fields: Mapping[str, FieldDecl]) -> Methods:
    found = Methods()
    for item in methods:
        marked = [m for d in item.decorator_list if (m := pydantic_decorator(d)) is not None]
        if len(marked) > 1:
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                "a method has one of `field_validator`, `model_validator`, `computed_field` and the serializers",
            )
        if not marked:
            continue
        kind, call = marked[0]
        if kind == "field_validator":
            found.validators.append(read_validator(item, call, fields))
        elif kind == "model_validator":
            read_model_validator(item, call, found)
        elif kind == "field_serializer":
            found.serializers += read_field_serializer(item, call, fields)
        elif kind == "model_serializer":
            found.whole.append(read_model_serializer(item, call))
        else:
            found.computed.append(read_computed(item, call))
    return found


def decorated_methods(methods: list[ast.FunctionDef]) -> dict[str, ast.FunctionDef]:
    return {m.name: copied(m) for m in methods if any(map(pydantic_decorator, m.decorator_list))}


def keep_decorators(methods: list[ast.FunctionDef], inherited: Mapping[str, ast.FunctionDef]) -> None:
    for item in methods:
        base = inherited.get(item.name)
        if base is None or any(isinstance(d, ast.Attribute) or pydantic_decorator(d) for d in item.decorator_list):
            continue
        kept = next(d for d in base.decorator_list if pydantic_decorator(d) is not None)
        item.decorator_list = [copied(kept), *(d for d in item.decorator_list if not named(d, ("override",)))]
        vars(item).update({mark: vars(base)[mark] for mark in (V1, ALWAYS) if mark in vars(base)})
        vars(item)[REPLACED] = vars(base).get(REPLACED, base)


def merged(
    parent: ModelDecl | None, base: ast.expr, config: Config, items: list[ast.AnnAssign]
) -> dict[str, FieldDecl]:
    fields = {f.name: with_aliases(f, config) for f in inherited_fields(parent, base)}
    for item in items:
        decl = with_aliases(parse_field(item), config)
        fields[decl.name] = decl
    return fields


def root_items(node: ast.ClassDef, base: ast.expr, items: list[ast.AnnAssign]) -> list[ast.AnnAssign]:
    others = [i for i in items if not (isinstance(i.target, ast.Name) and i.target.id == "root")]
    if others or len(items) > 1:
        raise error_at((others or items)[0], Code.INVALID_CLASS_DEFINITION, "a `RootModel` has one field, `root`")
    if items:
        return items
    if not isinstance(base, ast.Subscript):
        raise error_at(
            base, Code.INVALID_CLASS_DEFINITION, "`RootModel` takes the type it holds, `RootModel[list[str]]`"
        )
    target = placed(ast.Name("root", ast.Store()), base)
    made = placed(ast.AnnAssign(target, subscripts(base)[0], None, 1), base)
    node.body.insert(0, made)
    return [made]


def serializers_of(
    parent: ModelDecl | None, own: set[str], methods: Methods
) -> tuple[dict[str, SerializerDecl], SerializerDecl | None]:
    if len(methods.whole) > 1:
        raise error_at(methods.whole[1].node, Code.INVALID_CLASS_DEFINITION, "a model has one `model_serializer`")
    kept = [s for s in (parent.serializers.values() if parent is not None else []) if s.name not in own]
    whole = methods.whole[0] if methods.whole else None
    if whole is None and parent is not None and parent.whole is not None and parent.whole.name not in own:
        whole = parent.whole
    found: dict[str, SerializerDecl] = {}
    for made in [*kept, *methods.serializers]:
        if found.setdefault(made.field, made) is not made:
            message = f"`{made.field}` has two `field_serializer` methods, which pydantic rejects"
            raise error_at(made.node, Code.INVALID_CLASS_DEFINITION, message)
    return found, whole


def field_hooks(decl: ModelDecl, fields: Container[str]) -> set[str]:
    written = {s.name for s in decl.serializers.values() if s.inner and s.field in fields}
    return written | {v.node.name for v in decl.validators if is_hook(v) and v.fields[0] in fields}


def is_hook(v: Validator) -> bool:
    return v.node.name.startswith(HOOK)


def redefined(
    name: Callable[[Checked], str], inherited: list[Checked], made: list[Checked], own: Container[str]
) -> list[Checked]:
    found = {name(item): item for item in made}
    kept = {name(item): item for item in inherited if name(item) in found or name(item) not in own}
    return list({**kept, **found}.values())


def take_checks(decl: ModelDecl, parent: ModelDecl, methods: Methods, own: Container[str]) -> None:
    validators = redefined(lambda v: v.node.name, parent.validators, methods.validators, own)
    decl.validators = sorted(validators, key=lambda v: (is_v1(v.node), not is_hook(v)))
    before = redefined(lambda m: m.name, parent.before_models, methods.before, own)
    after = redefined(lambda m: m.name, parent.model_validators, methods.models, own)
    decl.before_models, decl.model_validators = in_v1_order(before), in_v1_order(after)
    decl.computed = redefined(lambda c: c.name, parent.computed, methods.computed, own)


def declare(
    node: ast.ClassDef,
    decls: dict[str, ModelDecl],
    functions: dict[str, ast.FunctionDef],
    variables: set[str],
    kinds: ModelKinds,
) -> ModelDecl:
    base = model_base(node, decls, kinds.roots)
    assert base is not None
    extra = [b for b in node.bases if b is not base and generic_params(b) is None]
    if extra:
        raise error_at(extra[0], Code.INVALID_CLASS_DEFINITION, "a model has one model base and `Generic[...]`")
    parent = decls.get(named_base(base) or "")
    body = read_body(node, kinds.options)
    kind = kinds.named(named_base(base)) if parent is None else parent.kind
    fresh = Config() if kind is None else kind.config()
    base_config = parent.config if parent is not None else fresh
    config = apply_config(base_config, {**class_settings(node), **body.settings})
    rooted = named_base(base) == "RootModel"
    root = rooted or (parent is not None and parent.root)
    check_extra(parent.config if parent is not None else None, config, root, node)
    fields = merged(parent, base, config, root_items(node, base, body.fields) if rooted else body.fields)
    if root and "root" in fields:
        fields["root"].root = True
    parent = with_every(parent, fields, [m.name for m in body.methods])
    inherited_marks = parent.decorated if parent is not None else {}
    keep_decorators(body.methods, inherited_marks)
    decorated = {**inherited_marks, **decorated_methods(body.methods)}
    methods = classify(body.methods, fields)
    if parent is not None:
        changed_text_settings(parent.config, config, node)
    own_fields = [f for f in fields.values() if any(f.node is item for item in body.fields)]
    hooks = annotated_hooks(own_fields, functions, config)
    methods.validators = [*hooks.validators, *methods.validators]
    methods.serializers += hooks.serializers
    node.body += [*hooks.methods, *(v.wrapper for v in methods.validators if v.wrapper is not None)]
    own = {m.name for m in body.methods} | replaced_hooks(parent, own_fields)
    methods.models += ready_methods(node, own, parent)
    if root and (methods.serializers or methods.whole):
        message = "a `RootModel` writes its `root` as it is; a serializer needs a model with fields"
        raise error_at((methods.serializers or methods.whole)[0].node, Code.INVALID_CLASS_DEFINITION, message)
    decl = ModelDecl(node, None if named_base(base) in kinds.roots else named_base(base), list(fields.values()), config)
    decl.doc, decl.type_vars, decl.root, decl.kind = body.doc, generic_names(node, variables), root, kind
    decl.decorated = decorated
    inherited_privates = parent.privates if parent is not None else []
    decl.privates = list({p.name: p for p in [*inherited_privates, *map(parse_private, body.privates)]}.values())
    decl.methods = frozenset({*fields, *own, *(parent.methods if parent is not None else ())})
    if parent is not None:
        own |= field_hooks(parent, {f.name for f in own_fields})
    take_checks(decl, parent or ModelDecl(node, None, [], config), methods, own)
    decl.fields = with_defaults_checked(decl.fields, decl.validators)
    decl.serializers, decl.whole = serializers_of(parent, own, methods)
    check_order(decl)
    check_before_models(decl)
    return decl


def replaced_hooks(parent: ModelDecl | None, fields: list[FieldDecl]) -> set[str]:
    if parent is None:
        return set()
    hooks = [(v.node.name, v.fields[0]) for v in parent.validators if v.node.name.startswith(HOOK)]
    hooks += [(s.name, s.field) for s in parent.serializers.values() if s.name.startswith(HOOK)]
    changed = {f.name for f in fields}
    return {name for name, held in hooks if held in changed}


def ready_methods(node: ast.ClassDef, written: Container[str], parent: ModelDecl | None) -> list[ast.FunctionDef]:
    called = vars(node).get(DATACLASS_MODEL) or (parent is not None and POST_INIT in parent.methods)
    if called or POST_INIT not in written:
        return []
    ready = parsed(f"def {READY}(self: inout[Self]) -> None:\n    self.{POST_INIT}(None)", node, ast.FunctionDef)
    node.body.append(ready)
    return [ready]


def in_v1_order(found: list[ast.FunctionDef]) -> list[ast.FunctionDef]:
    return sorted(found, key=lambda item: (item.name != READY, not is_v1(item)))


def fill_defaults(node: ast.Call, decl: ModelDecl) -> None:
    given = {kw.arg for kw in node.keywords}
    if needs_given(decl):
        masks = flag_masks(GIVEN, [f.name in given for f in decl.fields])
        node.keywords += [placed(ast.keyword(w, placed(ast.Constant(m), node)), node) for w, m in masks.items()]
    for f in decl.fields:
        if f.name not in given and f.filled is not None:
            filled = default_argument(decl, f, copied(f.filled), node)
            node.keywords.append(placed(ast.keyword(f.name, filled), node))


def widened(e: ast.expr, f: FieldDecl) -> ast.expr:
    parts = union_parts(f.annotation) or [f.annotation]
    number = int_literal(e.operand if isinstance(e, ast.UnaryOp) else e)
    if number is None or not any(named(part, ("float",)) for part in parts):
        return e
    if any(named(part, ("int",)) for part in parts):
        return e
    exact = placed(ast.Constant(float(number)), e)
    return placed(ast.UnaryOp(e.op, exact), e) if isinstance(e, ast.UnaryOp) else exact


def is_secret(f: FieldDecl) -> bool:
    return named(core_of(f.annotation)[0], ("SecretStr",))


def fitted(value: ast.expr, f: FieldDecl) -> ast.expr:
    if is_secret(f) and string_literal(value) is not None:
        return placed(ast.Call(loaded("SecretStr", value), [value], []), value)
    return widened(value, f)


def construct(node: ast.Call, decl: ModelDecl) -> None:
    if decl.root and len(node.args) == 1 and not node.keywords:
        node.keywords.append(placed(ast.keyword("root", node.args.pop()), node))
    if node.args and vars(decl.node).get(DATACLASS_MODEL):
        named_positionals(node, decl)
    if node.args:
        raise positional(node, decl)
    if any(kw.arg is None for kw in node.keywords):
        message = "`**` cannot unpack into a model, whose fields have their own types"
        raise error_at(next(kw.value for kw in node.keywords if kw.arg is None), Code.UNSUPPORTED_SYNTAX, message)
    check_tagged(node, decl)
    order = order_keywords(decl, node)
    split_extras(node, decl)
    for kw in [kw for kw in node.keywords if kw.arg != RAW]:
        if kw.arg == EXTRA_FIELD and allows(decl):
            continue
        target = keyed_field(decl, kw)
        node.keywords += key_keywords(decl, target, kw)
        kw.arg, kw.value = target.name, field_argument(kw.value, decl, target) or fitted(kw.value, target)
    node.keywords += order
    fill_defaults(node, decl)


def model_copied(node: ast.Call, method: ast.Attribute) -> ast.expr:
    if node.args or any(kw.arg not in ("update", "deep") for kw in node.keywords):
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`{method.attr}` takes the keywords `update` and `deep`")
    kept = [kw for kw in node.keywords if kw.arg == "deep"]
    chain: ast.expr = placed(ast.Call(method, [], kept), node)
    pairs, update = update_pairs(node), updated_with(node)
    if pairs is None and update is not None:
        return called_method(chain, FILL_GIVEN, [update], node)
    for key, value in pairs or []:
        chain = called_method(chain, f"{FILL_FIELD}{key}", [value], node)
    return chain


def keyword_display(pending: list[ast.keyword], at: ast.AST) -> list[ast.expr]:
    if not pending:
        return []
    keys = [placed(ast.Constant(kw.arg), at) for kw in pending]
    return [placed(ast.Dict(list(keys), [kw.value for kw in pending]), at)]


def spread(node: ast.Call, decl: ModelDecl) -> ast.expr:
    if node.args:
        raise positional(node, decl)
    parts: list[ast.expr] = []
    pending: list[ast.keyword] = []
    for kw in node.keywords:
        if kw.arg is not None:
            pending.append(kw)
            continue
        parts += [*keyword_display(pending, node), kw.value]
        pending = []
    parts += keyword_display(pending, node)
    return validated(node, decl.name, parts)


def read_whole(node: ast.Call, decl: ModelDecl) -> ast.expr:
    if node.args and not decl.root:
        raise positional(node, decl)
    return through_json(node, decl)


class Sites(Transformer):
    def __init__(self, decls: dict[str, ModelDecl], errors: Diagnostics, own: Container[str]) -> None:
        self.decls = decls
        self.errors = errors
        self.current: ModelDecl | None = None
        self.specs: dict[DumpSpec, int] = {}
        self.own = own
        self.settled: set[str] = set()
        self.kept: dict[int, tuple[ast.expr, ast.expr]] = {}

    def settle(self, decl: ModelDecl) -> None:
        if decl.name in self.settled:
            return
        self.settled.add(decl.name)
        for f in [*decl.fields, *decl.privates]:
            f.default, f.default_factory = self.kept_as(f.default), self.kept_as(f.default_factory)

    def kept_as(self, e: ast.expr | None) -> ast.expr | None:
        if e is None:
            return None
        if id(e) not in self.kept:
            made = self.visit(e)
            self.kept[id(e)] = self.kept[id(made)] = (e, made)
        return self.kept[id(e)][1]

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        outer, self.current = self.current, self.decls.get(node.name)
        if self.current is not None:
            self.settle(self.current)
        self.generic_visit(node)
        self.current = outer
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.Attribute:
        self.generic_visit(node)
        if node.attr == EXTRA_ATTRIBUTE:
            node.attr = EXTRA_FIELD
        if node.attr in REJECTED:
            with self.errors.within():
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{node.attr}` {REJECTED[node.attr]}")
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        with self.errors.within():
            refuse_models(node, self.decls)
        self.generic_visit(node)
        if takes_spec(node, self.own):
            with self.errors.within():
                with_spec(node, self.specs)
        with self.errors.within():
            return self.rewritten(raw_construct(node, self.decls) or schema_call(node, self.decls) or node)
        return node

    def rewritten(self, node: ast.Call) -> ast.expr:
        name = node.func.id if isinstance(node.func, ast.Name) else generic_name(node.func)
        decl = self.current if name == "cls" and self.current is not None else self.decls.get(name or "")
        if decl is not None:
            self.settle(decl)
        if decl is not None and decl.kind is not None:
            return decl.kind.call(node, decl, partial(keyed_field, decl), widened)
        if decl is not None and any(kw.arg is None for kw in node.keywords):
            return spread(node, decl)
        if decl is not None and decl.before_models and all(kw.arg != RAW for kw in node.keywords):
            return read_whole(node, decl)
        if decl is not None:
            construct(node, decl)
        elif isinstance(node.func, ast.Attribute) and copies_model(node, self.own):
            return model_copied(node, node.func)
        return node


def plain_field(f: FieldDecl) -> ast.AnnAssign:
    target = placed(ast.Name(f.name, ast.Store()), f.node)
    return placed(ast.AnnAssign(target, f.annotation, None, 1), f.node)


def fields_below(decl: ModelDecl, decls: Mapping[str, ModelDecl]) -> set[str]:
    found = {decl.name}
    for other in decls.values():
        if other.base in found:
            found.add(other.name)
    return {f.name for name in found for f in decls[name].fields}


def lower_class(decl: ModelDecl, scan: Scan, diverges: bool, decls: Mapping[str, ModelDecl], kinds: ModelKinds) -> None:
    node, kind, decl.diverges = decl.node, decl.kind, diverges
    own = [f for f in [*decl.fields, *decl.privates] if any(f.node is item for item in node.body)]
    body: list[ast.stmt] = [plain_field(f) for f in own]
    if decl.tracked:
        base = decls.get(decl.base or "")
        held = flag_words(SET_FIELD, len(base.fields)) if base is not None else []
        added = flag_words(SET_FIELD, len(decl.fields))[len(held) :]
        body += [
            relocated(ast.AnnAssign(ast.Name(word, ast.Store()), loaded("int", node), None, 1), node) for word in added
        ]
    if allows(decl) and decl.base is None:
        body.append(extra_declaration(node))
    body += methods_of([node])
    used = scan.used | {"model_validate"} if kind is not None or decl.before_models else scan.used
    body += before_methods(decl)
    body += [
        init_function(decl, "model_construct" in scan.used),
        *method_functions(decl, used, scan.updates, diverges, scan.mutated),
        *extra_updates(decl, scan.updates - fields_below(decl, decls)),
    ]
    body += setter_functions(decl, scan.assigned)
    body += v1_methods(decl, scan.used, decls)
    body += [] if kind is None else kind.methods(decl, decls)
    node.body = body
    node.bases = model_bases(node.bases, kinds.roots)
    node.keywords = []
    node.decorator_list = [relocated(ast.Name("dataclass", ast.Load()), node)]


def mentions(annotation: ast.expr, names: tuple[str, ...]) -> bool:
    for part in walk(annotation):
        text = string_literal(part) if isinstance(part, ast.expr) else None
        if named(part, names) or (text is not None and any(re.search(rf"\b{name}\b", text) for name in names)):
            return True
    return False


def written_types(decl: ModelDecl) -> list[ast.expr]:
    served = served_by(decl)
    replaced = {name for name, s in decl.serializers.items() if not s.json_only}
    return [
        *(f.annotation for f in decl.fields if f.name not in replaced),
        *(s.node.returns for s in served if s.node.returns is not None),
    ]


def diverging(decls: dict[str, ModelDecl], enums: set[str]) -> set[str]:
    found: set[str] = set()
    names = (*DIVERGES, *enums)
    grown = True
    while grown:
        grown = False
        for name, decl in decls.items():
            if name not in found and any(mentions(a, (*names, *found)) for a in written_types(decl)):
                found.add(name)
                grown = True
    return found


def holds_json(decl: ModelDecl) -> bool:
    return allows(decl) or bool(decl.before_models) or any(v.raw for v in decl.validators)


def settled(
    tree: ast.Module, decls: dict[str, ModelDecl], adapters: dict[str, Adapter], errors: Diagnostics
) -> tuple[dict[str, ModelDecl], dict[str, Adapter]]:
    errors.settle(tree)
    models = {node.name: decls[node.name] for node in classes_in(tree.body, decls)}
    return models, {name: adapter for name, adapter in adapters.items() if adapter.node in tree.body}


def lower_models(tree: ast.Module, errors: Diagnostics, tracked: bool, kinds: ModelKinds) -> Models:
    imported = take_imports(tree, errors, kinds)
    if not imported:
        return Models()
    scan = Scan()
    scan.visit(tree)
    adapters = take_adapters(tree, errors)
    aliases = take_aliases(tree)
    decls: dict[str, ModelDecl] = {}
    written: set[str] = set()
    functions, variables, taken = members(tree), type_variables(tree), known_names(tree)
    open_bounds(tree, kinds.roots)
    for node in list(tree.body):
        if isinstance(node, ast.ClassDef) and model_base(node, decls, kinds.roots) is not None:
            written.add(node.name)
            with errors.defining(node.name):
                take_failed_settings(node, errors)
                decls[node.name] = declare(node, decls, functions, variables, kinds)
                hold_defaults(tree, decls[node.name], functions, taken, errors)
                decls[node.name].tracked = (
                    tracked or "exclude_unset" in scan.keywords or "model_fields_set" in scan.used
                )
    scan.mutated = scan.mutating(decls)
    used = kinds.used(decls.values())
    plain = plain_classes(tree, decls)
    for decl in decls.values():
        with errors.within():
            check_types(decl, plain, taken)
    refuse_elsewhere(tree, aliases, errors)
    refuse_unread(tree, written, errors)
    if "model_fields" in scan.used:
        FieldKeys(tree, decls, errors).visit(tree)
    sites = Sites(decls, errors, keyword_methods(tree))
    sites.visit(tree)
    rewrite_calls(tree, adapters, errors)
    enums = {
        n.name for n in tree.body if isinstance(n, ast.ClassDef) and any(named_base(b) in ENUM_BASES for b in n.bases)
    }
    unlike, patterns = diverging(decls, enums), number_patterns(decls.values(), errors)
    detailed = mark_detailed(tree, decls.values())
    for decl in decls.values():
        with errors.defining(decl.name):
            lower_class(decl, scan, decl.name in unlike, decls, kinds)
    decls, adapters = settled(tree, decls, adapters, errors)
    if imported & set(CONSTRAINED):
        Unconstrained().visit(tree)
    if "SecretStr" in imported:
        add_secret(tree)
    first = support_anchor(tree, decls, adapters, "ValidationError" in imported)
    if first is not None:
        add_support(tree, first, scan.used, used)
    replace_adapters(tree, adapters, lambda a: mentions(a, (*DIVERGES, *enums, *unlike)))
    attach_details(tree, detailed)
    drop_annotated(tree)
    dumped = bool(decls) and bool(scan.used & set(JSON_METHODS))
    uses_json = detailed or bool(adapters) or bool(used) or dumped or any(map(holds_json, decls.values()))
    drops = "exclude_defaults" in scan.keywords
    return Models(decls, drops, uses_json, list(sites.specs), patterns)
