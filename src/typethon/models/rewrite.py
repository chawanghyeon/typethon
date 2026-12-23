import ast
import inspect
import re
from collections.abc import Collection, Container, Mapping
from dataclasses import dataclass, field
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.regex_compile import Regex
from typethon.middle.web_model import DumpSpec, flag_masks, flag_words
from typethon.models.aliases import refuse_elsewhere, substitute_aliases, take_aliases
from typethon.models.annotated import annotated_hooks, changed_text_settings, keep_value
from typethon.models.calls import RAW, FieldKeys, named_positionals, positional, raw_construct, schema_call
from typethon.models.classes import check_types, keyed_field, plain_classes
from typethon.models.computed import computed_decl
from typethon.models.details import attach_details, mark_detailed
from typethon.models.extra import EXTRA_ATTRIBUTE, EXTRA_FIELD, allows, check_extra, extra_declaration, split_extras
from typethon.models.fields import (
    ALIAS_GENERATORS,
    DATACLASS_MODEL,
    ComputedDecl,
    Config,
    FieldDecl,
    ModelDecl,
    SerializerDecl,
    Validator,
    apply_config,
    config_items,
    core_of,
    insert_located,
    located,
    parse_field,
    parse_private,
    served_by,
    with_aliases,
)
from typethon.models.generics import generic_names, inherited_fields, model_bases, open_bounds, type_variables
from typethon.models.info import rewrite_info
from typethon.models.settings import SETTINGS_SUPPORT, settings_call, settings_functions
from typethon.models.source import (
    GIVEN,
    SET_FIELD,
    helper_functions,
    init_function,
    key_keywords,
    method_functions,
    needs_given,
    number_patterns,
    support,
    validated,
)
from typethon.models.specs import DUMP_METHODS, with_spec
from typethon.models.type_adapters import Adapter, replace_adapters, rewrite_calls, take_adapters
from typethon.models.types import CONSTRAINED, Unconstrained
from typethon.syntax.astutil import (
    call_args,
    called_method,
    changes_part,
    classes_in,
    drop_empty_imports,
    field_name,
    generic_name,
    generic_params,
    int_literal,
    is_docstring,
    is_method,
    is_none,
    keyword_items,
    loaded,
    named,
    named_base,
    placed,
    string_literal,
    subscripts,
    union_parts,
)
from typethon.syntax.walk import Transformer, Visitor, copied, walk
from typethon.validate.class_shape import constant, is_field, members, methods_of
from typethon.validate.imports import renamed_import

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
ROOTS = ("BaseModel", "RootModel", "BaseSettings")
SETTINGS_NAMES = ("BaseSettings", "SettingsConfigDict", "SettingsError")
SETTINGS_MODULE = "pydantic_settings"
DECORATORS = ("field_validator", "model_validator", "computed_field", "field_serializer", "model_serializer")
WHEN_USED = ("always", "json")
SETTINGS_IMPORTS = ("os", "json")
SUPPORT_IMPORTS = (
    ("dataclasses", "dataclass"),
    ("typethon", "inout"),
    ("typethon", "own"),
    ("typethon", "borrow"),
    ("typing", "Literal"),
    ("typing", "Self"),
)
ENUM_BASES = ("Enum", "IntEnum", "StrEnum")
DIVERGES = ("set", "frozenset", "tuple", "Tuple", "bytes", "datetime", "date", "time", "timedelta", "Decimal", "UUID")
JSON_METHODS = ("model_dump", "model_validate", "model_updated", "model_json_schema", "sqlmodel_update")
MUTATORS = (
    "append",
    "extend",
    "insert",
    "remove",
    "pop",
    "clear",
    "sort",
    "reverse",
    "add",
    "discard",
    "update",
    "setdefault",
    "popitem",
    "intersection_update",
    "difference_update",
    "symmetric_difference_update",
)
SAFE_CALLS = (
    "len",
    "print",
    "sorted",
    "sum",
    "min",
    "max",
    "any",
    "all",
    "list",
    "set",
    "tuple",
    "dict",
    "str",
    "repr",
    "enumerate",
    "reversed",
    "zip",
    "isinstance",
    "int",
    "float",
    "bool",
    "range",
)
SAFE_METHODS = ("join", "count", "index", "startswith", "endswith", "get", "keys", "values", "items", "copy")
MODEL_MODES = ("before", "after")
SECRET_STR = """
class SecretStr:
    def __init__(self, secret_value: str) -> None:
        self.secret_value: str = secret_value

    def get_secret_value(self) -> str:
        return self.secret_value

    def __len__(self) -> int:
        return len(self.secret_value)

    def __str__(self) -> str:
        return "**********" if len(self.secret_value) > 0 else ""

    def __repr__(self) -> str:
        return "SecretStr('**********')" if len(self.secret_value) > 0 else "SecretStr('')"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SecretStr) and self.secret_value == other.secret_value
"""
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
    **dict.fromkeys(("AwareDatetime", "NaiveDatetime", "conbytes"), UNSEEN),
    "SerializationInfo": "gives a serializer the dump options, which a typed serializer does not take",
    "InstanceOf": "tests the class of a value without reading it, which a typed field never needs",
    "SkipValidation": "keeps a value unchecked, which a typed field never holds",
    "WrapSerializer": "runs a handler around the default writer, which typethon has no value for",
    "WrapValidator": "runs a handler around the default checks and merges their errors, which typethon does not do",
}
MOVED = {"BaseSettings": "moved to `pydantic_settings`, as `from pydantic_settings import BaseSettings`"}
REJECTED = {
    "model_rebuild": "has nothing to rebuild; typethon resolves every annotation when it compiles",
    "parse_obj": "is pydantic v1; call the model with typed arguments",
    "parse_raw": "is pydantic v1; use `model_validate_json(text)`",
}


@dataclass
class Models:
    decls: dict[str, ModelDecl] = field(default_factory=dict)
    drops_defaults: bool = False
    uses_json: bool = False
    fields_set: bool = False
    specs: list[DumpSpec] = field(default_factory=list)
    patterns: list[Regex] = field(default_factory=list)


@dataclass
class Body:
    fields: list[ast.AnnAssign] = field(default_factory=list)
    privates: list[ast.AnnAssign] = field(default_factory=list)
    methods: list[ast.FunctionDef] = field(default_factory=list)
    settings: dict[str, ast.expr] = field(default_factory=dict)
    doc: str | None = None


VALIDATION_ERROR = "class ValidationError(ValueError):\n    pass"


def pydantic_import(node: ast.stmt) -> bool:
    roots = ("pydantic", SETTINGS_MODULE)
    if isinstance(node, ast.ImportFrom):
        return (node.module or "").split(".")[0] in roots
    return isinstance(node, ast.Import) and any(a.name.split(".")[0] in roots for a in node.names)


def checked_import(node: ast.ImportFrom, alias: ast.alias) -> None:
    if (node.module or "").startswith("pydantic.v1"):
        message = (
            f"typethon has no `{node.module}`: it is the pydantic 1 API, which checks and writes models differently "
            "from pydantic 2, and typethon follows pydantic 2"
        )
        raise error_at(node, Code.UNRESOLVED_IMPORT, message, help_only(f"write `from pydantic import {alias.name}`"))
    modules = {"pydantic": SUPPORTED, "pydantic.alias_generators": ALIAS_GENERATORS, SETTINGS_MODULE: SETTINGS_NAMES}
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


def take_imports(tree: ast.Module, errors: Diagnostics) -> set[str]:
    found: set[str] = set()
    for node in [n for n in tree.body if pydantic_import(n)]:
        tree.body.remove(node)
        with errors.within():
            if not isinstance(node, ast.ImportFrom):
                message = "pydantic is imported by name, as `from pydantic import BaseModel`"
                raise error_at(node, Code.INVALID_IMPORT, message)
        for alias in node.names if isinstance(node, ast.ImportFrom) else []:
            found.add(alias.name)
            with errors.within():
                assert isinstance(node, ast.ImportFrom)
                checked_import(node, alias)
    return found


def updated_with(call: ast.Call) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == "update"), None)


def update_pairs(call: ast.Call) -> list[tuple[str, ast.expr]] | None:
    update = updated_with(call)
    if update is None or is_none(update):
        return []
    pairs: list[tuple[str, ast.expr]] = []
    if isinstance(update, ast.Dict):
        for key, value in zip(update.keys, update.values, strict=True):
            text = None if key is None else string_literal(key)
            if text is not None:
                pairs.append((text, value))
    if not isinstance(update, ast.Dict) or len(pairs) != len(update.keys):
        return None
    return pairs


def safe_callee(callee: str, decls: Container[str]) -> bool:
    if callee.startswith("."):
        return callee[1:] in SAFE_METHODS
    return callee in decls or callee in SAFE_CALLS


def reached(target: ast.expr) -> list[str]:
    found: list[str] = []
    node = target.value if isinstance(target, ast.Attribute) else target
    while isinstance(node, ast.Attribute | ast.Subscript):
        if isinstance(node, ast.Attribute):
            found.append(node.attr)
        node = node.value
    return found


def callee_of(func: ast.expr) -> str:
    if isinstance(func, ast.Attribute):
        return "." + func.attr
    if isinstance(func, ast.Subscript):
        return generic_name(func) or ""
    return func.id if isinstance(func, ast.Name) else ""


class Scan(Visitor):
    def __init__(self) -> None:
        self.used: set[str] = set()
        self.updates: set[str] = set()
        self.keywords: set[str] = set()
        self.mutated: set[str] = set()
        self.passed: list[tuple[str, str]] = []

    def stored(self, targets: list[ast.expr]) -> None:
        for target in targets:
            for part in walk(target):
                if changes_part(part):
                    self.mutated.update(reached(part))

    def visit_Assign(self, node: ast.Assign) -> None:
        self.stored(node.targets)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.stored([node.target])
        if isinstance(node.target, ast.Attribute):
            self.mutated.add(node.target.attr)
        self.generic_visit(node)

    def visit_Delete(self, node: ast.Delete) -> None:
        self.stored(node.targets)
        self.generic_visit(node)

    def mutating(self, decls: Container[str]) -> set[str]:
        lent = {attr for attr, callee in self.passed if not safe_callee(callee, decls)}
        return self.mutated | lent

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.used.add(node.attr)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        self.keywords |= {kw.arg for kw in node.keywords if kw.arg is not None}
        if any(kw.arg is None for kw in node.keywords):
            self.used |= {"model_validate"}
        if isinstance(node.func, ast.Attribute) and node.func.attr in MUTATORS:
            self.mutated.update(reached(node.func))
        self.passed += [(a.attr, callee_of(node.func)) for a in call_args(node) if isinstance(a, ast.Attribute)]
        if is_method(node, "model_copy"):
            pairs = update_pairs(node)
            self.updates |= {key for key, _ in pairs or []}
            self.used |= {"model_updated"} if pairs is None else set()
        self.generic_visit(node)


def model_base(node: ast.ClassDef, decls: Container[str]) -> ast.expr | None:
    return next((b for b in node.bases if (name := named_base(b)) in ROOTS or (name and name in decls)), None)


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
    if name.startswith("__") and name.endswith("__"):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"`{name}` is not a field of a model")
    return name.startswith("_")


def read_body(node: ast.ClassDef) -> Body:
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
            body.settings |= config_items(config[1].value)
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
    item.decorator_list = [located(ast.Name("classmethod", ast.Load()), item)]


def named_fields(call: ast.Call, fields: Container[str], what: str) -> list[str]:
    names: list[str] = []
    for arg in call.args:
        text = string_literal(arg)
        if text is None or text not in fields:
            raise error_at(arg, Code.INVALID_ARGUMENTS, f"`{what}` names fields the model declares")
        names.append(text)
    return names


def validator_targets(call: ast.Call, fields: Collection[str]) -> list[str]:
    if len(call.args) == 1 and string_literal(call.args[0]) == "*":
        return list(fields)
    return named_fields(call, fields, "field_validator")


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
    if mode == "before" and isinstance(value, ast.Name) and value.id in ("Any", "object"):
        message = "a `before` validator gets the value as the type of the field, which a typed call always passes"
        raise error_at(value, Code.INVALID_TYPE_FORM, message)
    only_classmethod(item)
    keep_value(item, value)
    reads = rewrite_info(item, names, fields)
    if len(a.args) == 3 and reads is None:
        raise error_at(
            a.args[2], Code.INVALID_CLASS_DEFINITION, "the third parameter of a validator is `info: ValidationInfo`"
        )
    return Validator(item.name, tuple(names), mode, item, *(reads or ((), False)))


class ReturnSelf(Transformer):
    def visit_Return(self, node: ast.Return) -> ast.Return:
        if node.value is not None and not named(node.value, ("self",)):
            raise error_at(node, Code.INVALID_RETURN_TYPE, "a model validator returns `self`")
        node.value = None
        return node


def read_model_validator(item: ast.FunctionDef, call: ast.Call | None) -> None:
    mode = next((string_literal(kw.value) for kw in call.keywords if kw.arg == "mode"), None) if call else None
    if mode != "after":
        message = (
            'only `@model_validator(mode="after")` is supported; the other modes get the raw input, a `dict[str, Any]`'
        )
        fix = help_only("change one value in a `before` `field_validator`, or check the fields in an `after` one")
        raise error_at(call or item, Code.UNSUPPORTED_SYNTAX, message, fix)
    if len(item.args.args) != 1 or item.args.args[0].arg != "self" or len(item.decorator_list) != 1:
        raise error_at(
            item, Code.INVALID_CLASS_DEFINITION, "an `after` model validator is a method that takes only `self`"
        )
    item.args.args[0].annotation = located(ast.parse("inout[Self]", mode="eval").body, item)
    item.returns = located(ast.Constant(None), item)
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
            read_model_validator(item, call)
            found.models.append(item)
        elif kind == "field_serializer":
            found.serializers += read_field_serializer(item, call, fields)
        elif kind == "model_serializer":
            found.whole.append(read_model_serializer(item, call))
        else:
            found.computed.append(read_computed(item, call))
    return found


def merged(
    parent: ModelDecl | None, base: ast.expr, config: Config, items: list[ast.AnnAssign]
) -> dict[str, FieldDecl]:
    fields = {f.name: f for f in inherited_fields(parent, base)}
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


def declare(
    node: ast.ClassDef, decls: dict[str, ModelDecl], functions: dict[str, ast.FunctionDef], variables: set[str]
) -> ModelDecl:
    base = model_base(node, decls)
    assert base is not None
    extra = [b for b in node.bases if b is not base and generic_params(b) is None]
    if extra:
        raise error_at(extra[0], Code.INVALID_CLASS_DEFINITION, "a model has one model base and `Generic[...]`")
    parent = decls.get(named_base(base) or "")
    body = read_body(node)
    fresh = Config(extra="forbid", settings=True) if named_base(base) == "BaseSettings" else Config()
    base_config = parent.config if parent is not None else fresh
    config = apply_config(base_config, {**class_settings(node), **body.settings})
    rooted = named_base(base) == "RootModel"
    root = rooted or (parent is not None and parent.root)
    check_extra(parent.config if parent is not None else None, config, root, node)
    fields = merged(parent, base, config, root_items(node, base, body.fields) if rooted else body.fields)
    if root and "root" in fields:
        fields["root"].root = True
    methods = classify(body.methods, fields)
    if parent is not None:
        changed_text_settings(parent.config, config, node)
    own_fields = [f for f in fields.values() if any(f.node is item for item in body.fields)]
    hooks = annotated_hooks(own_fields, functions, config)
    methods.validators = [*hooks.validators, *methods.validators]
    methods.serializers += hooks.serializers
    node.body += hooks.methods
    own = {m.name for m in body.methods}
    if root and (methods.serializers or methods.whole):
        message = "a `RootModel` writes its `root` as it is; a serializer needs a model with fields"
        raise error_at((methods.serializers or methods.whole)[0].node, Code.INVALID_CLASS_DEFINITION, message)
    decl = ModelDecl(node, None if named_base(base) in ROOTS else named_base(base), list(fields.values()), config)
    decl.doc, decl.type_vars, decl.root = body.doc, generic_names(node, variables), root
    inherited_privates = parent.privates if parent is not None else []
    decl.privates = list({p.name: p for p in [*inherited_privates, *map(parse_private, body.privates)]}.values())
    inherited = (parent.validators, parent.model_validators, parent.computed) if parent is not None else ([], [], [])
    decl.validators = [*(v for v in inherited[0] if v.name not in own), *methods.validators]
    decl.model_validators = [*(m for m in inherited[1] if m.name not in own), *methods.models]
    decl.computed = [*(c for c in inherited[2] if c.name not in own), *methods.computed]
    decl.serializers, decl.whole = serializers_of(parent, own, methods)
    return decl


def fill_defaults(node: ast.Call, decl: ModelDecl) -> None:
    given = {kw.arg for kw in node.keywords}
    if needs_given(decl):
        masks = flag_masks(GIVEN, [f.name in given for f in decl.fields])
        node.keywords += [placed(ast.keyword(w, placed(ast.Constant(m), node)), node) for w, m in masks.items()]
    for f in decl.fields:
        if f.name not in given and f.filled is not None:
            node.keywords.append(placed(ast.keyword(f.name, copied(f.filled)), node))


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
    split_extras(node, decl)
    for kw in [kw for kw in node.keywords if kw.arg != RAW]:
        if kw.arg == EXTRA_FIELD and allows(decl):
            continue
        target = keyed_field(decl, kw)
        node.keywords += key_keywords(decl, target, kw)
        kw.arg, kw.value = target.name, fitted(kw.value, target)
    fill_defaults(node, decl)


def model_copied(node: ast.Call, method: ast.Attribute) -> ast.expr:
    if node.args or any(kw.arg not in ("update", "deep") for kw in node.keywords):
        raise error_at(node, Code.INVALID_ARGUMENTS, "`model_copy` takes the keywords `update` and `deep`")
    kept = [kw for kw in node.keywords if kw.arg == "deep"]
    chain: ast.expr = placed(ast.Call(method, [], kept), node)
    pairs, update = update_pairs(node), updated_with(node)
    if pairs is None and update is not None:
        return called_method(chain, "model_updated", [update], node)
    for key, value in pairs or []:
        chain = called_method(chain, f"model_with_{key}", [value], node)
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


class Sites(Transformer):
    def __init__(self, decls: dict[str, ModelDecl], errors: Diagnostics) -> None:
        self.decls = decls
        self.errors = errors
        self.current: ModelDecl | None = None
        self.specs: dict[DumpSpec, int] = {}

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        outer, self.current = self.current, self.decls.get(node.name)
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
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr in DUMP_METHODS:
            with self.errors.within():
                with_spec(node, self.specs)
        with self.errors.within():
            return self.rewritten(raw_construct(node, self.decls) or schema_call(node, self.decls) or node)
        return node

    def rewritten(self, node: ast.Call) -> ast.expr:
        name = node.func.id if isinstance(node.func, ast.Name) else generic_name(node.func)
        decl = self.current if name == "cls" and self.current is not None else self.decls.get(name or "")
        if decl is not None and decl.config.settings:
            return settings_call(node, decl, partial(keyed_field, decl), widened)
        if decl is not None and any(kw.arg is None for kw in node.keywords):
            return spread(node, decl)
        if decl is not None:
            construct(node, decl)
        elif isinstance(node.func, ast.Attribute) and node.func.attr == "model_copy":
            return model_copied(node, node.func)
        return node


def plain_field(f: FieldDecl) -> ast.AnnAssign:
    target = placed(ast.Name(f.name, ast.Store()), f.node)
    return placed(ast.AnnAssign(target, f.annotation, None, 1), f.node)


def lower_class(decl: ModelDecl, scan: "Scan", diverges: bool, decls: Mapping[str, ModelDecl]) -> None:
    node = decl.node
    own = [f for f in [*decl.fields, *decl.privates] if any(f.node is item for item in node.body)]
    body: list[ast.stmt] = [plain_field(f) for f in own]
    if decl.tracked:
        base = decls.get(decl.base or "")
        held = flag_words(SET_FIELD, len(base.fields)) if base is not None else []
        added = flag_words(SET_FIELD, len(decl.fields))[len(held) :]
        body += [located(ast.parse(f"{word}: int").body[0], node) for word in added]
    if allows(decl) and decl.base is None:
        body.append(extra_declaration(node))
    body += methods_of([node])
    used = scan.used | {"model_validate"} if decl.config.settings else scan.used
    body += [
        init_function(decl, "model_construct" in scan.used),
        *method_functions(decl, used, scan.updates, diverges, scan.mutated),
    ]
    body += settings_functions(decl, decls)
    node.body = body
    node.bases = model_bases(node.bases, ROOTS)
    node.keywords = []
    node.decorator_list = [located(ast.Name("dataclass", ast.Load()), node)]


def insert_at(tree: ast.Module) -> int:
    index = 0
    for node in tree.body:
        if not (is_docstring(node) or (isinstance(node, ast.ImportFrom) and node.module == "__future__")):
            break
        index += 1
    return index


def support_anchor(tree: ast.Module, decls: dict[str, ModelDecl], adapters: dict[str, Adapter]) -> ast.stmt | None:
    models = classes_in(tree.body, decls)
    return models[0] if models else next((a.node for a in adapters.values()), None)


def add_support(tree: ast.Module, first: ast.stmt, used: set[str], settings: bool) -> None:
    at = tree.body.index(first)
    made = ast.parse(VALIDATION_ERROR).body
    tree.body[at:at] = [located(n, first) for n in [*made, *helper_functions(first)]]
    imports: list[ast.stmt] = [ast.ImportFrom(module, [ast.alias(name)], 0) for module, name in SUPPORT_IMPORTS]
    if "model_copy" in used:
        imports.append(ast.Import([ast.alias("copy")]))
    if settings:
        tree.body[at:at] = support(SETTINGS_SUPPORT, first)
        imports += [ast.Import([ast.alias(name)]) for name in SETTINGS_IMPORTS]
    start = insert_at(tree)
    anchor = tree.body[start] if start < len(tree.body) else first
    insert_located(tree, start, imports, anchor)


def add_secret(tree: ast.Module) -> None:
    start = insert_at(tree)
    if start < len(tree.body):
        insert_located(tree, start, ast.parse(SECRET_STR).body, tree.body[start])


def drop_annotated(tree: ast.Module) -> None:
    if any(isinstance(n, ast.Name) and n.id == "Annotated" for n in walk(tree)):
        return
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "typing":
            node.names = [a for a in node.names if a.name != "Annotated"]
    drop_empty_imports(tree)


def mentions(annotation: ast.expr, names: tuple[str, ...]) -> bool:
    for part in walk(annotation):
        text = string_literal(part) if isinstance(part, ast.expr) else None
        if named(part, names) or (text is not None and any(re.search(rf"\b{name}\b", text) for name in names)):
            return True
    return False


def written_types(decl: ModelDecl) -> list[ast.expr]:
    served = served_by(decl)
    return [*(f.annotation for f in decl.fields), *(s.node.returns for s in served if s.node.returns is not None)]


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


def lower_models(tree: ast.Module, errors: Diagnostics, tracked: bool = False) -> Models:
    imported = take_imports(tree, errors)
    if not imported:
        return Models()
    scan = Scan()
    scan.visit(tree)
    adapters = take_adapters(tree, errors)
    aliases = take_aliases(tree)
    decls: dict[str, ModelDecl] = {}
    functions, variables = members(tree), type_variables(tree)
    open_bounds(tree)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and model_base(node, decls) is not None:
            with errors.within():
                substitute_aliases(node, aliases)
                decls[node.name] = declare(node, decls, functions, variables)
                decls[node.name].tracked = (
                    tracked or "exclude_unset" in scan.keywords or "model_fields_set" in scan.used
                )
    scan.mutated = scan.mutating(decls)
    settings = any(d.config.settings for d in decls.values())
    plain = plain_classes(tree, decls)
    for decl in decls.values():
        with errors.within():
            check_types(decl, plain)
    with errors.within():
        refuse_elsewhere(tree, aliases)
    if "model_fields" in scan.used:
        FieldKeys(tree, decls, errors).visit(tree)
    sites = Sites(decls, errors)
    sites.visit(tree)
    rewrite_calls(tree, adapters, errors)
    enums = {
        n.name for n in tree.body if isinstance(n, ast.ClassDef) and any(named_base(b) in ENUM_BASES for b in n.bases)
    }
    unlike, patterns = diverging(decls, enums), number_patterns(decls.values(), errors)
    detailed = mark_detailed(tree, decls.values())
    for decl in decls.values():
        with errors.within():
            lower_class(decl, scan, decl.name in unlike, decls)
    errors.abort_if_errors()
    if imported & set(CONSTRAINED):
        Unconstrained().visit(tree)
    if "SecretStr" in imported:
        add_secret(tree)
    first = support_anchor(tree, decls, adapters)
    if first is not None:
        add_support(tree, first, scan.used, settings)
    replace_adapters(tree, adapters, lambda a: mentions(a, (*DIVERGES, *enums, *unlike)))
    attach_details(tree, detailed)
    drop_annotated(tree)
    dumped = bool(decls) and bool(scan.used & set(JSON_METHODS))
    uses_json = detailed or bool(adapters) or settings or dumped or any(map(allows, decls.values()))
    drops, fields_set = "exclude_defaults" in scan.keywords, "model_fields_set" in scan.used
    return Models(decls, drops, uses_json, fields_set, list(sites.specs), patterns)
