import ast
import operator
import re
from dataclasses import dataclass, field, replace
from types import UnionType

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.fastapi.web_model import Dependency, ParamKind, RouteParam, SecurityScheme, WebApp
from typethon.libraries.json.crossing import Constraints, ModelField
from typethon.libraries.pydantic.crossing import SECRET
from typethon.libraries.pydantic.email_tables import EMAIL, NAME_EMAIL
from typethon.libraries.pydantic.fields import WRITTEN_TABLE, text_keyed
from typethon.libraries.pydantic.limits import ENDLESS, ZONED, is_limited, limited_type, made_bound
from typethon.libraries.pydantic.types import nested
from typethon.libraries.pydantic.url_types import is_url
from typethon.middle.library import Distinct, Libraries
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    NONE,
    PRIMS,
    STR,
    Bound,
    ClassT,
    DictT,
    EnumT,
    ListT,
    OptT,
    Prim,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    members_of,
    show,
)
from typethon.syntax.annotation_parts import (
    annotated_layer,
    carries_metadata,
    subscripts,
    union_parts,
    unquoted,
    written_members,
)
from typethon.syntax.arguments import keyword_defaults, positional_defaults
from typethon.syntax.astutil import placed, source_text, tree_text
from typethon.syntax.calls import called_name, keyword_values, starred
from typethon.syntax.contracts import contract_of
from typethon.syntax.declarations import annotated_fields, defines
from typethon.syntax.expressions import is_ellipsis, is_none, is_number, literal_type_name, name_attribute
from typethon.syntax.flow import has_yield
from typethon.syntax.names import without_names
from typethon.syntax.new_nodes import subscripted
from typethon.syntax.walk import own_nodes, walk
from typethon.validate.class_shape import constant, declared_alias, initializer, is_type_form

WEB_ROOTS = ("fastapi", "starlette")
SAME_AS = {"ORJSONResponse": "JSONResponse", "starlette.exceptions.HTTPException": "StarletteHTTPException"}
ANNOTATED = ("typing.Annotated", "typing_extensions.Annotated")
STATUS = re.compile(r"^(?:fastapi|starlette)\.status\.(?:HTTP_(?=\d{3}_)|WS_(?=\d{4}_))(\d+)_\w+$")
MARKERS = {
    "Path": ParamKind.PATH,
    "Query": ParamKind.QUERY,
    "Header": ParamKind.HEADER,
    "Cookie": ParamKind.COOKIE,
    "Body": ParamKind.BODY,
    "Form": ParamKind.FORM,
    "File": ParamKind.FILE,
}
DEPENDS = ("Depends", "Security")
SPECIAL = {
    "Request": ParamKind.REQUEST,
    "Response": ParamKind.RESPONSE,
    "BackgroundTasks": ParamKind.BACKGROUND,
    "SecurityScopes": ParamKind.SCOPES,
    "WebSocket": ParamKind.WEBSOCKET,
}
UNSUPPORTED_SPECIAL = ("HTTPConnection",)
DEPENDS_OPTIONS = ("dependency", "use_cache", "scopes", "scope")
SHARED_OPTIONS = (
    "default",
    "alias",
    "title",
    "description",
    "deprecated",
    "examples",
    "include_in_schema",
    "openapi_examples",
    "json_schema_extra",
)
CONSTRAINT_OPTIONS = ("gt", "ge", "lt", "le", "multiple_of", "min_length", "max_length", "pattern")
DIGIT_OPTIONS = ("max_digits", "decimal_places")
EXTRA_OPTIONS = {
    ParamKind.HEADER: ("convert_underscores",),
    ParamKind.BODY: ("embed", "discriminator"),
    ParamKind.FORM: ("discriminator",),
}
SCALARS = (INT, FLOAT, BOOL, STR, BYTES)
ENUM_BASES = ("Enum", "IntEnum", "StrEnum", "Flag", "IntFlag")
BODY_KINDS = (ParamKind.BODY, ParamKind.FORM, ParamKind.FILE)
FORM_KINDS = (ParamKind.FORM, ParamKind.FILE)
Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
Function = ast.FunctionDef | ast.AsyncFunctionDef


class ClassName(str):
    pass


@dataclass
class ScopedDependency(Dependency):
    scopes: tuple[str, ...] = ()
    uses_scopes: bool = False


@dataclass
class Imports:
    names: dict[str, str] = field(default_factory=dict)

    def add(self, node: ast.Import | ast.ImportFrom) -> None:
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                if node.module and not node.level:
                    self.names[a.asname or a.name] = f"{node.module}.{a.name}"
            return
        for a in node.names:
            root = a.name.split(".")[0]
            self.names[a.asname or root] = a.name if a.asname else root

    def qualified(self, e: ast.expr) -> str | None:
        if isinstance(e, ast.Name):
            return self.names.get(e.id)
        if isinstance(e, ast.Attribute):
            head = self.qualified(e.value)
            return None if head is None else f"{head}.{e.attr}"
        return None

    def web_path(self, e: ast.expr) -> str | None:
        q = self.qualified(e)
        return None if q is None or q.split(".")[0] not in WEB_ROOTS else q

    def web_name(self, e: ast.expr) -> str | None:
        q = self.web_path(contract_of(e)[1])
        if q is None:
            return None
        found = q.rsplit(".", 1)[-1]
        return SAME_AS.get(q, SAME_AS.get(found, found))

    def status(self, e: ast.expr) -> int | None:
        q = self.qualified(e)
        found = STATUS.match(q) if q is not None else None
        return int(found.group(1)) if found else None


@dataclass
class Unit:
    imports: Imports
    defs: dict[str, Definition] = field(default_factory=dict)
    constants: dict[str, ast.expr] = field(default_factory=dict)
    aliases: dict[str, ast.expr] = field(default_factory=dict)
    models: set[str] = field(default_factory=set)
    enums: set[str] = field(default_factory=set)
    schemes: dict[str, SecurityScheme] = field(default_factory=dict)
    changed: set[str] = field(default_factory=set)
    libraries: Libraries = field(default_factory=Libraries)

    def distinct_in(self, e: ast.expr) -> Distinct | None:
        named = (self.libraries.distinct_named(n.id) for n in walk(e) if isinstance(n, ast.Name))
        return next((kind for kind in named if kind is not None), None)

    def function(self, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
        found = self.defs[name]
        assert isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef)
        return found

    def defined(self, e: ast.expr) -> Definition | None:
        return self.defs.get(e.id) if isinstance(e, ast.Name) else None

    def is_class(self, name: str) -> bool:
        return isinstance(self.defs.get(name), ast.ClassDef)

    def instance_of(self, name: str) -> ast.ClassDef | None:
        value = self.constants.get(name)
        found = None if value is None else self.defs.get(called_name(value) or "")
        return found if isinstance(found, ast.ClassDef) else None

    def method_named(self, cls: ast.ClassDef, name: str) -> Function | None:
        for item in cls.body:
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) and item.name == name:
                return item
        parents = (self.defined(base) for base in cls.bases)
        return next((m for p in parents if isinstance(p, ast.ClassDef) and (m := self.method_named(p, name))), None)

    def is_model_name(self, name: str) -> bool:
        return name.partition("[")[0] in self.models

    def note_class(self, node: ast.ClassDef) -> None:
        bases = {leaf(b) for b in node.bases}
        if (
            bases & {"BaseModel", "RootModel", "BaseSettings"}
            or bases & self.models
            or any(leaf(d) == "dataclass" for d in node.decorator_list)
        ):
            self.models.add(node.name)
        if bases & {*ENUM_BASES, *self.enums}:
            self.enums.add(node.name)


@dataclass(frozen=True)
class Callee:
    name: str
    call: str
    node: Definition
    receiver: bool


GUESSED = "guessed_type"
MUTATORS = (
    "append",
    "extend",
    "insert",
    "remove",
    "pop",
    "clear",
    "update",
    "add",
    "discard",
    "sort",
    "reverse",
    "setdefault",
    "popitem",
)


def callee_of(unit: Unit, e: ast.expr) -> Callee | None:
    found = unit.defined(e)
    if found is not None:
        return Callee(found.name, found.name, found, False)
    holder, method = (e, "__call__") if isinstance(e, ast.Name) else (None, "")
    attribute = name_attribute(e)
    if attribute is not None and isinstance(attribute.value, ast.Name):
        holder, method = attribute.value, attribute.attr
    cls = unit.instance_of(holder.id) if holder is not None else None
    node = unit.method_named(cls, method) if cls is not None else None
    if holder is None or node is None:
        return None
    call = f"{holder.id}.{method}"
    return Callee(holder.id if method == "__call__" else call, call, node, True)


def leaf(e: ast.expr) -> str | None:
    if isinstance(e, ast.Name):
        return e.id
    if isinstance(e, ast.Attribute):
        return e.attr
    if isinstance(e, ast.Call):
        return leaf(e.func)
    return leaf(e.value) if isinstance(e, ast.Subscript) else None


def changed_places(node: ast.AST) -> list[ast.expr]:
    if isinstance(node, ast.Assign | ast.Delete):
        return list(node.targets)
    if isinstance(node, ast.AugAssign | ast.AnnAssign):
        return [node.target]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in MUTATORS:
        return [node.func.value]
    return []


def root_of(e: ast.expr) -> str:
    while isinstance(e, ast.Attribute | ast.Subscript):
        e = e.value
    return e.id if isinstance(e, ast.Name) else ""


def names_type(value: ast.expr, unit: Unit) -> bool:
    return is_type_form(value, {*PRIMS, *unit.defs, *unit.aliases}) and not carries_metadata(value)


def unit_of(tree: ast.Module) -> Unit:
    unit = Unit(Imports())
    for node in tree.body:
        if isinstance(node, ast.Import | ast.ImportFrom):
            unit.imports.add(node)
        elif defines(node):
            unit.defs[node.name] = node
            if isinstance(node, ast.ClassDef):
                unit.note_class(node)
        elif (alias := declared_alias(node)) is not None:
            unit.aliases[alias[0]] = alias[1]
        elif (found := constant(node)) is not None:
            unit.constants[found[0]] = found[1].value
            if isinstance(node, ast.Assign) and names_type(node.value, unit):
                unit.aliases[found[0]] = node.value
        else:
            unit.changed |= {root_of(e) for part in walk(node) for e in changed_places(part)}
    return unit


def one_argument(e: ast.Subscript) -> ast.expr:
    parts = subscripts(e)
    if len(parts) != 1:
        raise error_at(e, Code.INVALID_GENERIC, f"`{source_text(e)}` takes one type argument")
    return parts[0]


def listed(e: ast.Subscript, unit: Unit) -> Type:
    return ListT(field_type(one_argument(e), unit))


def setted(e: ast.Subscript, unit: Unit) -> Type:
    return SetT(field_type(one_argument(e), unit))


def mapped(e: ast.Subscript, unit: Unit) -> Type:
    parts = subscripts(e)
    if len(parts) != 2:
        raise error_at(e, Code.INVALID_GENERIC, f"`{source_text(e)}` takes a key type and a value type")
    return DictT(field_type(parts[0], unit), field_type(parts[1], unit))


def tupled(e: ast.Subscript, unit: Unit) -> Type:
    parts = subscripts(e)
    if len(parts) == 2 and is_ellipsis(parts[1]):
        return VarTupleT(field_type(parts[0], unit))
    return TupleT(tuple(field_type(p, unit) for p in parts))


def optional(e: ast.Subscript, unit: Unit) -> Type:
    return union_of([field_type(one_argument(e), unit), NONE])


def united(e: ast.Subscript, unit: Unit) -> Type:
    return union_of([field_type(p, unit) for p in subscripts(e)])


def annotated(e: ast.Subscript, unit: Unit) -> Type:
    nested(e)
    return field_type(annotated_layer(e)[0], unit)


def literal_type(e: ast.Subscript, unit: Unit) -> Type:
    values = [part.value for part in subscripts(e) if isinstance(part, ast.Constant)]
    kinds: list[Type] = [INT if isinstance(v, int) else STR for v in values if v is not None]
    return union_of([*dict.fromkeys(kinds), *([NONE] if None in values else [])])


APP_FIELDS = {
    "openapi_url": "openapi_url",
    "title": "title",
    "version": "version",
    "summary": "summary",
    "description": "description",
    "docs_url": "docs_url",
    "redoc_url": "redoc_url",
    "root_path": "root_path",
    "swagger_ui_oauth2_redirect_url": "oauth2_redirect",
    "swagger_ui_parameters": "swagger_parameters",
    "swagger_ui_init_oauth": "swagger_oauth",
}
WHOLE_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
ANY = Prim("Any")
READ_AT_START = (
    "an option of a middleware, and `title`, `summary`, `description`, `version`, `openapi_url`, `docs_url` and "
    "`redoc_url` of `FastAPI(...)`, may hold one"
)
ONE_TEXT = (NAME_EMAIL, SECRET)
LOOSE = {"EmailStr": EMAIL, "SecretStr": SECRET, "Any": ANY, "object": ANY, "dict": DictT(STR, ANY), "list": ListT(ANY)}
STANDARD = (
    "uuid.UUID",
    "datetime.datetime",
    "datetime.date",
    "datetime.time",
    "datetime.timedelta",
    "decimal.Decimal",
)


def lent(e: ast.Subscript, unit: Unit) -> Type:
    return field_type(e.slice, unit)


SUBSCRIPTS = {
    "inout": lent,
    "own": lent,
    "list": listed,
    "List": listed,
    "Sequence": listed,
    "set": setted,
    "Set": setted,
    "frozenset": setted,
    "dict": mapped,
    "Dict": mapped,
    "Mapping": mapped,
    "tuple": tupled,
    "Tuple": tupled,
    "Optional": optional,
    "Union": united,
    "Annotated": annotated,
    "Literal": literal_type,
}


def union_of(parts: list[Type]) -> Type:
    flat = [m for part in parts for m in members_of(part)]
    nullable = any(p == NONE or isinstance(p, OptT) for p in flat)
    kept = [p.inner if isinstance(p, OptT) else p for p in flat if p != NONE]
    core = kept[0] if len(kept) == 1 else UnionT(tuple(kept))
    return OptT(core) if nullable else core


def named_type(e: ast.Name, unit: Unit) -> Type:
    if is_limited(e.id) or e.id in LOOSE:
        return LOOSE.get(e.id) or limited_type(e.id)
    standard = unit.imports.names.get(e.id, e.id)
    if standard in STANDARD:
        return Prim(standard.rsplit(".", 1)[-1])
    primitive = next((t for t in SCALARS if isinstance(t, Prim) and t.name == e.id), None)
    if primitive is not None:
        return primitive
    if e.id in unit.enums:
        return EnumT(e.id)
    if e.id in unit.defs or unit.imports.names.get(e.id, "").endswith(".UploadFile"):
        return ClassT(e.id)
    made = unit.constants.get(e.id)
    new_type = isinstance(made, ast.Call) and called_name(made) == "NewType" and len(made.args) == 2
    held = made.args[1] if new_type else unit.aliases.get(e.id)
    if held is None:
        raise error_at(e, Code.UNRESOLVED_REFERENCE, f"`{e.id}` is not a type of this program")
    return field_type(held, replace(unit, aliases=without_names(unit.aliases, {e.id})))


def generic_instance(e: ast.Subscript, unit: Unit) -> Type | None:
    name = leaf(e.value)
    if not isinstance(unit.defs.get(name or ""), ast.ClassDef):
        return None
    return ClassT(f"{name}[{', '.join(show(field_type(p, unit)) for p in subscripts(e))}]")


def subscripted_type(e: ast.Subscript, unit: Unit) -> Type | None:
    build = SUBSCRIPTS.get(leaf(e.value) or "")
    return build(e, unit) if build is not None else generic_instance(e, unit)


def field_type(e: ast.expr, unit: Unit) -> Type:
    e = unquoted(e)
    if isinstance(e, ast.Constant) and e.value is None:
        return NONE
    if isinstance(e, ast.Name):
        return named_type(e, unit)
    if isinstance(e, ast.Attribute) and unit.imports.web_name(e) == "UploadFile":
        return ClassT("UploadFile")
    if isinstance(e, ast.Attribute) and unit.imports.qualified(e) in STANDARD:
        return Prim(e.attr)
    if isinstance(e, ast.Subscript):
        made = subscripted_type(e, unit)
        if made is not None:
            return made
    parts = union_parts(e)
    if parts is not None:
        return union_of([field_type(p, unit) for p in parts])
    raise error_at(e, Code.INVALID_TYPE_FORM, f"`{source_text(e)}` is not a type a route parameter can have")


def parts_of(t: Type) -> list[Type]:
    if isinstance(t, OptT):
        return [t.inner]
    return list(t.members) if isinstance(t, UnionT) else []


def is_complex(t: Type) -> bool:
    if is_url(t) or t in ONE_TEXT:
        return False
    if isinstance(t, ListT | SetT | DictT | TupleT | ClassT):
        return True
    return any(is_complex(p) for p in parts_of(t))


def is_mutable(t: Type) -> bool:
    if isinstance(t, TupleT):
        return any(map(is_mutable, t.elems))
    if isinstance(t, OptT | UnionT):
        return any(map(is_mutable, parts_of(t)))
    return is_complex(t)


def is_file(t: Type) -> bool:
    if isinstance(t, ClassT):
        return t.name == "UploadFile"
    if isinstance(t, ListT):
        return is_file(t.elem)
    return any(is_file(p) for p in parts_of(t))


def is_scalar(t: Type) -> bool:
    if isinstance(t, Prim | EnumT) or is_url(t) or t in ONE_TEXT:
        return True
    if isinstance(t, ListT | SetT):
        return is_scalar(t.elem)
    if isinstance(t, TupleT):
        return all(is_scalar(e) for e in t.elems)
    return bool(parts_of(t)) and all(is_scalar(p) for p in parts_of(t))


def settings_class(cls: ast.ClassDef, unit: Unit) -> bool:
    for base in cls.bases:
        parent = unit.defined(base)
        if leaf(base) == "BaseSettings" or (isinstance(parent, ast.ClassDef) and settings_class(parent, unit)):
            return True
    return False


class Literals:
    def __init__(self, unit: Unit) -> None:
        self.unit = unit
        self.apps: dict[str, WebApp] = {}

    def value(self, e: ast.expr) -> object:
        return getattr(self, f"lit_{type(e).__name__}", self.lit_other)(e)

    def known(self, e: ast.expr) -> bool:
        try:
            self.value(e)
        except CompileError:
            return False
        return True

    def lit_other(self, e: ast.expr) -> object:
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{source_text(e)}` must be a literal, known at compile time")

    def lit_Constant(self, e: ast.Constant) -> object:
        return e.value

    def lit_UnaryOp(self, e: ast.UnaryOp) -> object:
        operand = self.value(e.operand)
        if isinstance(e.op, ast.USub) and isinstance(operand, int | float):
            return -operand
        return self.lit_other(e)

    def lit_BinOp(self, e: ast.BinOp) -> object:
        left, right = map(self.value, (e.left, e.right))
        if isinstance(e.op, ast.Add) and isinstance(left, str) and isinstance(right, str):
            return left + right
        whole = all(isinstance(v, int) and not isinstance(v, bool) for v in (left, right))
        step = WHOLE_OPERATORS.get(type(e.op))
        if not whole or step is None:
            return self.lit_other(e)
        assert isinstance(left, int) and isinstance(right, int)
        return step(left, right)

    def lit_List(self, e: ast.List) -> object:
        return [self.value(x) for x in e.elts]

    def lit_Set(self, e: ast.Set) -> object:
        return [self.value(x) for x in e.elts]

    def lit_Tuple(self, e: ast.Tuple) -> object:
        return [self.value(x) for x in e.elts]

    def lit_Dict(self, e: ast.Dict) -> object:
        found: dict[object, object] = {}
        for key, value in zip(e.keys, e.values, strict=True):
            if key is not None:
                found[self.value(key)] = self.value(value)
                continue
            spread = self.value(value)
            if not isinstance(spread, dict):
                return self.lit_other(e)
            found.update(spread)
        return found

    def lit_Attribute(self, e: ast.Attribute) -> object:
        status = self.unit.imports.status(e)
        if status is not None:
            return status
        app = self.apps.get(e.value.id) if isinstance(e.value, ast.Name) else None
        if app is not None and e.attr in APP_FIELDS:
            return self.lit_other(e) if e.attr in app.runtime else getattr(app, APP_FIELDS[e.attr])
        member = self.enum_member(e) or self.object_field(e)
        return self.lit_other(e) if member is None else self.value(member)

    def settings_value(self, e: ast.Attribute) -> bool:
        holder = self.unit.constants.get(e.value.id) if isinstance(e.value, ast.Name) else e.value
        made = self.unit.defs.get(called_name(holder) or "") if isinstance(holder, ast.Call) else None
        returns = made.returns if isinstance(made, ast.FunctionDef) else None
        cls = self.unit.defs.get(leaf(returns) or "") if returns is not None else made
        return isinstance(cls, ast.ClassDef) and settings_class(cls, self.unit)

    def object_field(self, e: ast.Attribute) -> ast.expr | None:
        if self.settings_value(e):
            message = f"`{source_text(e)}` is read when the program runs, as a field of `BaseSettings` is"
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, message, help_only(READ_AT_START))
        if isinstance(e.value, ast.Name) and e.value.id in self.unit.changed:
            return None
        made = self.unit.constants.get(e.value.id) if isinstance(e.value, ast.Name) else None
        cls = self.unit.defs.get(called_name(made) or "") if made is not None else None
        if not isinstance(made, ast.Call) or not isinstance(cls, ast.ClassDef) or any(map(defines, cls.body)):
            return None
        defaults = {arg.arg: value for arg, value in class_signature(cls)}
        given = dict(zip(defaults, made.args, strict=False)) | keyword_values(made)
        return given.get(e.attr) or defaults.get(e.attr)

    def enum_member(self, e: ast.Attribute) -> ast.expr | None:
        owner = self.unit.defs.get(e.value.id) if isinstance(e.value, ast.Name) else None
        if not isinstance(owner, ast.ClassDef) or owner.name not in self.unit.enums:
            return None
        for item in owner.body:
            found = constant(item)
            if found is not None and found[0] == e.attr:
                return found[1].value
        return None

    def lit_Name(self, e: ast.Name) -> object:
        if e.id in self.unit.constants and e.id not in self.unit.changed:
            return self.value(self.unit.constants[e.id])
        if self.unit.is_class(e.id):
            return ClassName(e.id)
        return self.lit_other(e)


def keywords(call: ast.Call) -> dict[str, ast.expr]:
    found: dict[str, ast.expr] = {}
    for kw in call.keywords:
        if kw.arg is None:
            raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, "`**` arguments are not supported in a FastAPI call")
        found[kw.arg] = kw.value
    return found


@dataclass
class Marker:
    name: str
    call: ast.Call
    options: dict[str, ast.expr]
    first: ast.expr | None


def marker(e: ast.expr, unit: Unit) -> Marker | None:
    if not isinstance(e, ast.Call):
        return None
    name = unit.imports.web_name(e.func)
    if name not in MARKERS and name not in DEPENDS:
        return None
    assert name is not None
    if len(e.args) > 1 or starred(e.args):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes its first argument by position and the rest by name")
    options, given = keywords(e), e.args[0] if e.args else None
    if name in MARKERS and given is not None:
        options["default"] = given
    return Marker(name, e, options, given or options.get("dependency"))


def split_annotated(ann: ast.expr, unit: Unit) -> tuple[ast.expr, list[ast.expr]]:
    ann = unquoted(ann)
    if isinstance(ann, ast.Subscript) and unit.imports.qualified(ann.value) in ANNOTATED:
        return annotated_layer(ann)
    return ann, []


def contract_inside(ann: ast.expr, unit: Unit) -> ast.expr:
    mode, held = contract_of(ann)
    base, metadata = split_annotated(held, unit)
    if mode is None or not metadata or not isinstance(held, ast.Subscript):
        return ann
    parts = placed(ast.Tuple([subscripted(mode, base), *metadata], ast.Load()), held)
    return placed(ast.Subscript(held.value, parts, ast.Load()), ann)


def has_markers(value: ast.expr, unit: Unit) -> bool:
    return any(marker(m, unit) is not None for m in split_annotated(value, unit)[1])


def take_aliases(tree: ast.Module, unit: Unit) -> None:
    values = {**unit.constants, **unit.aliases}.values()
    marked = [value for value in values if isinstance(value, ast.Subscript) and has_markers(value, unit)]
    for node in walk(tree):
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation is not None:
            node.annotation = contract_inside(node.annotation, unit)
    tree.body = [n for n in tree.body if not any(value is getattr(n, "value", None) for value in marked)]


def is_generator(node: Definition) -> bool:
    return not isinstance(node, ast.ClassDef) and has_yield(own_nodes(node))


def texts_in(value: object) -> list[str] | None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        return None
    return [str(v) for v in value]


def inferred_return(node: Function) -> str:
    nodes = own_nodes(node)
    if has_yield(nodes):
        valued = any(isinstance(n, ast.Yield) and n.value is not None for n in nodes)
    else:
        valued = any(isinstance(n, ast.Return) and n.value is not None and not is_none(n.value) for n in nodes)
    return "" if valued else "None"


def written_return(node: Function) -> str:
    return inferred_return(node) if node.returns is None else tree_text(node.returns)


def signature(node: Function) -> list[tuple[ast.arg, ast.expr | None]]:
    a = node.args
    if a.vararg is not None or a.kwarg is not None:
        raise error_at(
            node, Code.UNSUPPORTED_SYNTAX, f"`{node.name}` takes `*args` or `**kwargs`, which FastAPI cannot read"
        )
    return [*positional_defaults(a), *keyword_defaults(a)]


def class_signature(node: ast.ClassDef) -> list[tuple[ast.arg, ast.expr | None]]:
    init = initializer(node)
    if init is not None:
        return signature(init)[1:]
    fields = annotated_fields(node)
    return [
        (placed(ast.arg(arg=f.target.id, annotation=f.annotation), f), f.value)
        for f in fields
        if isinstance(f.target, ast.Name)
    ]


def given_value(options: dict[str, ast.expr], name: str, literals: Literals) -> object:
    return literals.value(options[name]) if name in options else None


def wrong_kind(options: dict[str, ast.expr], name: str, words: str) -> CompileError:
    return error_at(options[name], Code.INVALID_ARGUMENT_TYPE, f"`{name}` is {words}")


def number(options: dict[str, ast.expr], name: str, literals: Literals) -> int | float | None:
    value = given_value(options, name, literals)
    if value is None or is_number(value):
        return value
    raise wrong_kind(options, name, "a number")


def bound(options: dict[str, ast.expr], name: str, literals: Literals) -> Bound | None:
    made = made_bound(options[name]) if name in options else None
    return number(options, name, literals) if made is None else made


def text_option(options: dict[str, ast.expr], name: str, literals: Literals) -> str | None:
    value = given_value(options, name, literals)
    if value is None or isinstance(value, str):
        return value
    raise wrong_kind(options, name, "a text")


def flag(options: dict[str, ast.expr], name: str, literals: Literals, otherwise: bool) -> bool:
    value = given_value(options, name, literals)
    if value is None or isinstance(value, bool):
        return otherwise if value is None else value
    raise wrong_kind(options, name, "`True` or `False`")


def length(options: dict[str, ast.expr], name: str, literals: Literals) -> int | None:
    value = number(options, name, literals)
    if value is not None and not isinstance(value, int):
        raise error_at(options[name], Code.INVALID_ARGUMENT_TYPE, f"`{name}` is a whole number")
    return value


def tag_order(c: Constraints, annotation: ast.expr | None) -> Constraints:
    return c if c.discriminator is None else replace(c, order=written_members(annotation))


def constraints_of(options: dict[str, ast.expr], literals: Literals) -> Constraints:
    return Constraints(
        gt=bound(options, "gt", literals),
        ge=bound(options, "ge", literals),
        lt=bound(options, "lt", literals),
        le=bound(options, "le", literals),
        multiple_of=bound(options, "multiple_of", literals),
        min_length=length(options, "min_length", literals),
        max_length=length(options, "max_length", literals),
        pattern=text_option(options, "pattern", literals),
        max_digits=length(options, "max_digits", literals),
        decimal_places=length(options, "decimal_places", literals),
        discriminator=text_option(options, "discriminator", literals),
        zoned=length(options, ZONED, literals),
        allow_inf_nan=None if given_value(options, ENDLESS, literals) in (None, True) else False,
    )


def check_options(name: str, kind: ParamKind, options: dict[str, ast.expr]) -> None:
    allowed = (*SHARED_OPTIONS, *CONSTRAINT_OPTIONS, *DIGIT_OPTIONS, ZONED, ENDLESS, *EXTRA_OPTIONS.get(kind, ()))
    for option, value in options.items():
        if option not in allowed:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{name}({option}=...)` is not supported yet")


def check_depends(chosen: Marker, literals: Literals) -> None:
    for option, value in chosen.options.items():
        if option not in DEPENDS_OPTIONS:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{chosen.name}({option}=...)` is not supported yet")
    scope = given_value(chosen.options, "scope", literals)
    if scope not in (None, "function", "request", "lifespan"):
        raise wrong_kind(chosen.options, "scope", '`"function"`, `"request"` or `"lifespan"`')
    if scope == "lifespan" and not flag(chosen.options, "use_cache", literals, True):
        raise error_at(
            chosen.options["use_cache"],
            Code.INVALID_ARGUMENTS,
            '`Depends(scope="lifespan")` runs once at startup, so it needs `use_cache=True`',
        )


def alias_of(arg: ast.arg, kind: ParamKind, options: dict[str, ast.expr], literals: Literals) -> str | None:
    given = text_option(options, "alias", literals)
    if given is not None or kind is not ParamKind.HEADER:
        return given
    kept = arg.arg if "_" in arg.arg else None
    return arg.arg.replace("_", "-") if kept and flag(options, "convert_underscores", literals, True) else kept


def table_of(
    e: ast.expr, literals: Literals, key: type | UnionType, shape: str
) -> list[tuple[object, dict[object, object]]]:
    value = literals.value(e)
    if not isinstance(value, dict) or not all(isinstance(k, key) and isinstance(v, dict) for k, v in value.items()):
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, shape)
    return list(value.items())


def openapi_examples(options: dict[str, ast.expr], literals: Literals) -> dict[str, object] | None:
    if "openapi_examples" not in options:
        return None
    shape = '`openapi_examples` maps a name to an example, as `{"normal": {"summary": "Normal", "value": 1}}`'
    return {str(k): v for k, v in table_of(options["openapi_examples"], literals, str, shape)}


def model_field(arg: ast.arg, t: Type, kind: ParamKind, options: dict[str, ast.expr], unit: Unit) -> ModelField:
    literals = Literals(unit)
    examples = literals.value(options["examples"]) if "examples" in options else []
    return ModelField(
        name=arg.arg,
        type=t,
        node=arg,
        alias=alias_of(arg, kind, options, literals),
        constraints=tag_order(constraints_of(options, literals), arg.annotation),
        title=text_option(options, "title", literals),
        description=text_option(options, "description", literals),
        examples=examples if isinstance(examples, list) else [examples],
        deprecated=flag(options, "deprecated", literals, False),
        include_in_schema=flag(options, "include_in_schema", literals, True),
        openapi_examples=openapi_examples(options, literals),
        convert_underscores=flag(options, "convert_underscores", literals, True),
        schema_extra=schema_extra(options, literals),
    )


def schema_extra(options: dict[str, ast.expr], literals: Literals) -> dict[str, object]:
    if "json_schema_extra" not in options:
        return {}
    given = options["json_schema_extra"]
    return text_keyed(given, literals.value(given), WRITTEN_TABLE.format(name="json_schema_extra"))


def own_scopes(options: dict[str, ast.expr], literals: Literals) -> tuple[str, ...]:
    if "scopes" not in options:
        return ()
    value = literals.value(options["scopes"])
    if not isinstance(value, list) or not all(isinstance(item, str) and item.split() == [item] for item in value):
        raise wrong_kind(options, "scopes", "a list written out of texts without spaces")
    return tuple(value)


def uses_scopes(params: list[RouteParam]) -> bool:
    return any(
        p.kind is ParamKind.SCOPES or (isinstance(p.depends, ScopedDependency) and p.depends.uses_scopes)
        for p in params
    )


def cache_key(dep: Dependency) -> str:
    used = isinstance(dep, ScopedDependency) and dep.uses_scopes
    return f"{dep.func}|{','.join(sorted(set(dep.scopes))) if used else ''}|{dep.scope}"


def literal_kind(default: ast.expr | None) -> str:
    return literal_type_name(default) or "str"
