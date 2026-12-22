import ast
import copy
import operator
import re
from dataclasses import dataclass, field
from types import UnionType

from typethon.astutil import (
    bound_arguments,
    called_name,
    defines,
    has_yield,
    is_ellipsis,
    is_number,
    keyword_defaults,
    own_nodes,
    placed,
    positional_defaults,
    source_text,
    starred,
    subscripts,
    union_parts,
    unquoted,
)
from typethon.class_shape import constant, initializer
from typethon.codes import Code
from typethon.errors import CompileError, error_at, help_only
from typethon.model_fields import text_keyed
from typethon.model_types import expand
from typethon.types import (
    BOOL,
    BYTES,
    EMAIL,
    FLOAT,
    INT,
    NAME_EMAIL,
    NONE,
    STR,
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
from typethon.url_types import is_url
from typethon.web_model import Constraints, Dependency, ModelField, ParamKind, RouteParam, Security, SecurityScheme

WEB_ROOTS = ("fastapi", "starlette")
ANNOTATED = ("typing.Annotated", "typing_extensions.Annotated")
STATUS = re.compile(r"^(?:fastapi|starlette)\.status\.HTTP_(\d{3})_\w+$")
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
EXTRA_OPTIONS = {ParamKind.HEADER: ("convert_underscores",), ParamKind.BODY: ("embed",)}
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

    def web_name(self, e: ast.expr) -> str | None:
        q = self.qualified(e)
        return q.rsplit(".", 1)[-1] if q is not None and q.split(".")[0] in WEB_ROOTS else None

    def status(self, e: ast.expr) -> int | None:
        q = self.qualified(e)
        found = STATUS.match(q) if q is not None else None
        return int(found.group(1)) if found else None


@dataclass
class Unit:
    imports: Imports
    defs: dict[str, Definition] = field(default_factory=dict)
    constants: dict[str, ast.expr] = field(default_factory=dict)
    models: set[str] = field(default_factory=set)
    enums: set[str] = field(default_factory=set)
    schemes: dict[str, SecurityScheme] = field(default_factory=dict)

    def function(self, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
        found = self.defs[name]
        assert isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef)
        return found

    def defined(self, e: ast.expr) -> Definition | None:
        return self.defs.get(e.id) if isinstance(e, ast.Name) else None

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


def callee_of(unit: Unit, e: ast.expr) -> Callee | None:
    found = unit.defined(e)
    if found is not None:
        return Callee(found.name, found.name, found, False)
    holder, method = (e, "__call__") if isinstance(e, ast.Name) else (None, "")
    if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name):
        holder, method = e.value, e.attr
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


def unit_of(tree: ast.Module) -> Unit:
    unit = Unit(Imports())
    for node in tree.body:
        if isinstance(node, ast.Import | ast.ImportFrom):
            unit.imports.add(node)
        elif defines(node):
            unit.defs[node.name] = node
            if isinstance(node, ast.ClassDef):
                unit.note_class(node)
        elif (found := constant(node)) is not None:
            unit.constants[found[0]] = found[1].value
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
    return field_type(subscripts(e)[0], unit)


def literal_type(e: ast.Subscript, unit: Unit) -> Type:
    values = [part.value for part in subscripts(e) if isinstance(part, ast.Constant)]
    kinds: list[Type] = [INT if isinstance(v, int) else STR for v in values if v is not None]
    return union_of([*dict.fromkeys(kinds), *([NONE] if None in values else [])])


WHOLE_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
ANY = Prim("Any")
LOOSE = {"EmailStr": EMAIL, "Any": ANY, "object": ANY, "dict": DictT(STR, ANY), "list": ListT(ANY)}
STANDARD = (
    "uuid.UUID",
    "datetime.datetime",
    "datetime.date",
    "datetime.time",
    "datetime.timedelta",
    "decimal.Decimal",
)
SUBSCRIPTS = {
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
    if e.id in LOOSE:
        return LOOSE[e.id]
    if unit.imports.names.get(e.id) in STANDARD:
        return Prim(unit.imports.names[e.id].rsplit(".", 1)[-1])
    primitive = next((t for t in SCALARS if isinstance(t, Prim) and t.name == e.id), None)
    if primitive is not None:
        return primitive
    if e.id in unit.enums:
        return EnumT(e.id)
    if e.id in unit.defs or unit.imports.names.get(e.id, "").endswith(".UploadFile"):
        return ClassT(e.id)
    raise error_at(e, Code.UNRESOLVED_REFERENCE, f"`{e.id}` is not a type of this program")


def generic_instance(e: ast.Subscript, unit: Unit) -> Type | None:
    name = leaf(e.value)
    if not isinstance(unit.defs.get(name or ""), ast.ClassDef):
        return None
    return ClassT(f"{name}[{', '.join(show(field_type(p, unit)) for p in subscripts(e))}]")


def subscripted(e: ast.Subscript, unit: Unit) -> Type | None:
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
        made = subscripted(e, unit)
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
    if is_url(t) or t == NAME_EMAIL:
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
    if isinstance(t, Prim | EnumT) or is_url(t) or t == NAME_EMAIL:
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
        self.runtime: list[ast.expr] | None = None

    def value(self, e: ast.expr) -> object:
        return getattr(self, f"lit_{type(e).__name__}", self.lit_other)(e)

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
        member = self.enum_member(e) or self.object_field(e)
        return self.lit_other(e) if member is None else self.value(member)

    def settings_value(self, e: ast.Attribute) -> bool:
        holder = self.unit.constants.get(e.value.id) if isinstance(e.value, ast.Name) else e.value
        made = self.unit.defs.get(called_name(holder) or "") if isinstance(holder, ast.Call) else None
        returns = made.returns if isinstance(made, ast.FunctionDef) else None
        cls = self.unit.defs.get(leaf(returns) or "") if returns is not None else made
        return isinstance(cls, ast.ClassDef) and settings_class(cls, self.unit)

    def read_when_running(self, e: ast.Attribute) -> ast.expr:
        if self.runtime is None:
            message = f"`{source_text(e)}` is read when the program runs, as a field of `BaseSettings` is"
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                message,
                help_only("only `title`, `summary`, `description` and `version` of `FastAPI(...)` may hold one"),
            )
        self.runtime.append(e)
        return placed(ast.Constant(""), e)

    def object_field(self, e: ast.Attribute) -> ast.expr | None:
        if self.settings_value(e):
            return self.read_when_running(e)
        made = self.unit.constants.get(e.value.id) if isinstance(e.value, ast.Name) else None
        cls = self.unit.defs.get(called_name(made) or "") if made is not None else None
        if not isinstance(made, ast.Call) or not isinstance(cls, ast.ClassDef) or any(map(defines, cls.body)):
            return None
        defaults = {arg.arg: value for arg, value in class_signature(cls)}
        given = bound_arguments(defaults, made)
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
        if e.id in self.unit.constants:
            return self.value(self.unit.constants[e.id])
        if isinstance(self.unit.defs.get(e.id), ast.ClassDef):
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
        parts = subscripts(ann)
        return parts[0], parts[1:]
    return ann, []


class AliasExpander(ast.NodeTransformer):
    def __init__(self, aliases: dict[str, ast.expr]) -> None:
        self.aliases = aliases

    def visit_Name(self, node: ast.Name) -> ast.expr:
        found = self.aliases.get(node.id)
        return node if found is None else self.visit(copy.deepcopy(found))


def has_markers(value: ast.expr, unit: Unit) -> bool:
    return any(marker(m, unit) is not None for m in split_annotated(value, unit)[1])


def expand_aliases(tree: ast.Module, unit: Unit) -> None:
    marked: dict[str, ast.expr] = {
        name: value
        for name, value in unit.constants.items()
        if isinstance(value, ast.Subscript) and has_markers(value, unit)
    }
    if not marked:
        return
    expander = AliasExpander(marked)
    for node in ast.walk(tree):
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation is not None:
            node.annotation = expander.visit(node.annotation)
    tree.body = [n for n in tree.body if not any(value is getattr(n, "value", None) for value in marked.values())]


def is_generator(node: Definition) -> bool:
    return not isinstance(node, ast.ClassDef) and has_yield(own_nodes(node))


def texts_in(value: object) -> list[str] | None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        return None
    return [str(v) for v in value]


def returns_of(node: Function) -> ast.expr:
    if node.returns is None:
        raise error_at(
            node,
            Code.MISSING_ANNOTATION,
            f"`{node.name}` needs a return type, as `-> Session`, for the routes that use it",
        )
    return node.returns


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
    fields = [i for i in node.body if isinstance(i, ast.AnnAssign) and isinstance(i.target, ast.Name)]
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


def constraints_of(options: dict[str, ast.expr], literals: Literals) -> Constraints:
    return Constraints(
        gt=number(options, "gt", literals),
        ge=number(options, "ge", literals),
        lt=number(options, "lt", literals),
        le=number(options, "le", literals),
        multiple_of=number(options, "multiple_of", literals),
        min_length=length(options, "min_length", literals),
        max_length=length(options, "max_length", literals),
        pattern=text_option(options, "pattern", literals),
        max_digits=length(options, "max_digits", literals),
        decimal_places=length(options, "decimal_places", literals),
    )


def check_options(name: str, kind: ParamKind, options: dict[str, ast.expr]) -> None:
    allowed = (*SHARED_OPTIONS, *CONSTRAINT_OPTIONS, *DIGIT_OPTIONS, *EXTRA_OPTIONS.get(kind, ()))
    for option, value in options.items():
        if option not in allowed:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{name}({option}=...)` is not supported yet")


def check_depends(chosen: Marker, literals: Literals) -> None:
    for option, value in chosen.options.items():
        if option not in DEPENDS_OPTIONS:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{chosen.name}({option}=...)` is not supported yet")
    scope = given_value(chosen.options, "scope", literals)
    if scope not in (None, "function", "request"):
        raise wrong_kind(chosen.options, "scope", '`"function"` or `"request"`')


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
        constraints=constraints_of(options, literals),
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
    return text_keyed(given, literals.value(given), "`json_schema_extra` is a dict with text keys, written out")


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
    return f"{dep.func}|{','.join(sorted(set(dep.scopes))) if used else ''}"


class Classifier:
    def __init__(self, unit: Unit, path_names: frozenset[str], overrides: dict[str, ast.expr] | None = None) -> None:
        self.unit = unit
        self.path_names = path_names
        self.overrides = overrides or {}
        self.stack: list[str] = []
        self.chain: tuple[str, ...] = ()

    def params(self, node: Definition, receiver: bool = False) -> list[RouteParam]:
        pairs = class_signature(node) if isinstance(node, ast.ClassDef) else signature(node)[1 if receiver else 0 :]
        return [self.param(arg, default) for arg, default in pairs]

    def chosen(
        self, arg: ast.arg, metadata: list[ast.expr], default: ast.expr | None
    ) -> tuple[Marker | None, ast.expr | None]:
        found = [m for m in (marker(e, self.unit) for e in metadata) if m is not None]
        written = None if default is None else marker(default, self.unit)
        if found and written is not None:
            raise error_at(
                arg,
                Code.INVALID_ARGUMENTS,
                f"`{arg.arg}` names its FastAPI marker in `Annotated` and again as its default",
            )
        if written is not None:
            return written, None
        return (found[-1] if found else None), default

    def param(self, arg: ast.arg, default: ast.expr | None) -> RouteParam:
        if arg.annotation is None:
            raise error_at(
                arg,
                Code.MISSING_ANNOTATION,
                f"`{arg.arg}` needs a type: FastAPI reads where its value comes from in the annotation",
            )
        base, metadata = split_annotated(arg.annotation, self.unit)
        chosen, plain = self.chosen(arg, metadata, default)
        if chosen is not None and chosen.name in DEPENDS:
            return self.dependency_param(arg, base, chosen, plain)
        special = self.special(arg, base)
        return special if special is not None else self.field_param(arg, base, chosen, plain)

    def special(self, arg: ast.arg, base: ast.expr) -> RouteParam | None:
        name = self.unit.imports.web_name(base)
        if name in UNSUPPORTED_SPECIAL:
            raise error_at(base, Code.UNSUPPORTED_SYNTAX, f"`{name}` parameters are not supported yet")
        if name not in SPECIAL:
            return None
        return RouteParam(arg.arg, SPECIAL[name], ModelField(arg.arg, ClassT(name), arg), scopes=self.chain)

    def is_model(self, t: Type) -> bool:
        inner = t.inner if isinstance(t, OptT) else t
        return isinstance(inner, ClassT) and self.unit.is_model_name(inner.name)

    def kind(self, arg: ast.arg, t: Type, chosen: Marker | None) -> ParamKind:
        in_path = arg.arg in self.path_names
        if chosen is not None:
            kind = MARKERS[chosen.name]
            if in_path != (kind is ParamKind.PATH):
                where = "is in the path, so it is a `Path` parameter" if in_path else "is not in the path of the route"
                raise error_at(arg, Code.INVALID_ARGUMENTS, f"`{arg.arg}` {where}")
            return kind
        if in_path:
            return ParamKind.PATH
        if is_file(t):
            return ParamKind.FILE
        return ParamKind.BODY if is_complex(t) else ParamKind.QUERY

    def default_of(
        self, arg: ast.arg, kind: ParamKind, options: dict[str, ast.expr], plain: ast.expr | None
    ) -> ast.expr | None:
        if "default" in options and plain is not None:
            raise error_at(
                plain, Code.INVALID_ARGUMENTS, f"`{arg.arg}` gives its default in `Annotated` and again as its value"
            )
        given = options.get("default", plain)
        required = given is None or is_ellipsis(given)
        if kind is ParamKind.PATH and not required:
            raise error_at(
                arg, Code.INVALID_ARGUMENTS, f"the path parameter `{arg.arg}` is always given, so it takes no default"
            )
        return None if required else given

    def field_param(self, arg: ast.arg, base: ast.expr, chosen: Marker | None, plain: ast.expr | None) -> RouteParam:
        base, limits = expand(base)
        t = field_type(base, self.unit)
        kind = self.kind(arg, t, chosen)
        options = {**limits, **({} if chosen is None else chosen.options)}
        check_options(chosen.name if chosen else kind.value, kind, options)
        if kind not in BODY_KINDS and not is_scalar(t) and not (chosen is not None and self.is_model(t)):
            raise error_at(
                base,
                Code.INVALID_ARGUMENT_TYPE,
                f"a {kind.value} parameter is a scalar or a list of scalars, so `{source_text(base)}` goes in the body",
            )
        info = model_field(arg, t, kind, options, self.unit)
        info.default = self.default_of(arg, kind, options, plain)
        embed = flag(options, "embed", Literals(self.unit), False)
        return RouteParam(arg.arg, kind, info, embed)

    def dependency_param(self, arg: ast.arg, base: ast.expr, chosen: Marker, plain: ast.expr | None) -> RouteParam:
        if plain is not None:
            raise error_at(
                plain,
                Code.INVALID_ARGUMENTS,
                f"`{arg.arg}` has `{chosen.name}` in `Annotated`, so it takes no default value",
            )
        callee = chosen.first if chosen.first is not None else base
        dep = self.dependency(callee, chosen)
        return RouteParam(
            arg.arg, ParamKind.DEPENDS, ModelField(arg.arg, field_type(base, self.unit), arg), depends=dep
        )

    def dependency(self, callee: ast.expr, chosen: Marker, overridable: bool = True) -> ScopedDependency:
        literals = Literals(self.unit)
        check_depends(chosen, literals)
        own = own_scopes(chosen.options, literals)
        target = callee_of(self.unit, callee)
        if target is None:
            raise error_at(
                callee,
                Code.UNSUPPORTED_SYNTAX,
                f"`{source_text(callee)}` is not a function, class, callable object or method of this program; "
                "a security scheme object is not supported yet",
            )
        if target.name in self.stack:
            raise error_at(callee, Code.INVALID_CALL, f"`{target.name}` depends on itself")
        yields = is_generator(target.node)
        if yields and target.receiver:
            raise error_at(target.node, Code.UNSUPPORTED_SYNTAX, "a method used as a dependency does not yield yet")
        outer, self.chain = self.chain, tuple(dict.fromkeys([*self.chain, *own]))
        self.stack.append(target.name)
        params = self.params(target.node, target.receiver)
        found = self.overridden(target, chosen) if overridable else None
        self.stack.pop()
        chain, self.chain = self.chain, outer
        scheme = self.unit.schemes.get(target.name)
        return ScopedDependency(
            func=target.name,
            params=params,
            is_async=isinstance(target.node, ast.AsyncFunctionDef),
            yields=yields,
            use_cache=flag(chosen.options, "use_cache", literals, True),
            call=target.call,
            returns=self.returned(target),
            override=found,
            security=Security(scheme, own) if scheme is not None or chosen.name == "Security" else None,
            scopes=chain,
            uses_scopes=bool(own) or scheme is not None or uses_scopes(params),
        )

    def returned(self, target: Callee) -> str | None:
        node = target.node
        return source_text(returns_of(node)) if target.receiver and not isinstance(node, ast.ClassDef) else None

    def overridden(self, target: Callee, chosen: Marker) -> ScopedDependency | None:
        given = self.overrides.get(target.name)
        if given is None:
            return None
        found = self.dependency(given, Marker("Depends", chosen.call, {}, given), False)
        if flat_body(found.params, []):
            raise error_at(given, Code.UNSUPPORTED_SYNTAX, "a function that overrides a dependency reads no body")
        return found


def route_dependency(
    e: ast.expr, unit: Unit, path_names: frozenset[str], overrides: dict[str, ast.expr] | None = None
) -> ScopedDependency:
    found = marker(e, unit)
    if found is None or found.name not in DEPENDS or found.first is None:
        raise error_at(
            e,
            Code.INVALID_ARGUMENTS,
            "`dependencies` holds `Depends(function)` calls",
            help_only("write `Depends(function)`"),
        )
    return Classifier(unit, path_names, overrides).dependency(found.first, found)


def flat_body(params: list[RouteParam], dependencies: list[Dependency]) -> list[RouteParam]:
    own = [p for p in params if p.kind in BODY_KINDS]
    nested = [q for d in dependencies for q in flat_body(d.params, [])]
    below = [q for p in params if p.depends is not None for q in flat_body(p.depends.params, [])]
    return [*own, *nested, *below]


def embeds_body(fields: list[RouteParam], unit: Unit) -> bool:
    if not fields:
        return False
    if len({f.name for f in fields}) > 1 or fields[0].embed:
        return True
    first = fields[0]
    is_model = isinstance(first.info.type, ClassT) and unit.is_model_name(first.info.type.name)
    return first.kind in FORM_KINDS and not is_model


def path_names_of(template: str) -> frozenset[str]:
    return frozenset(m.group(1) for m in re.finditer(r"\{([^}:]+)(?::[^}]*)?\}", template))


def has_marker(e: ast.expr | None, unit: Unit) -> bool:
    return e is not None and marker(e, unit) is not None


def unmarked(ann: ast.expr, unit: Unit) -> ast.expr:
    base, metadata = split_annotated(ann, unit)
    return base if any(marker(m, unit) is not None for m in metadata) else ann


def touched(arg: ast.arg, default: ast.expr | None, unit: Unit) -> bool:
    if arg.annotation is not None and unmarked(arg.annotation, unit) is not arg.annotation:
        return True
    return has_marker(default, unit)


def rewrite_signature(node: Function, unit: Unit, receiver: bool = False) -> None:
    if node.args.vararg is not None or node.args.kwarg is not None:
        return
    pairs = signature(node)
    kept, rest = (pairs[:1], pairs[1:]) if receiver else ([], pairs)
    if not any(touched(arg, default, unit) for arg, default in rest):
        return
    for arg, _ in rest:
        if arg.annotation is not None:
            arg.annotation = unmarked(arg.annotation, unit)
    node.args.posonlyargs = []
    node.args.args = [arg for arg, _ in kept]
    node.args.defaults = []
    node.args.kwonlyargs = [arg for arg, _ in rest]
    node.args.kw_defaults = [None if has_marker(d, unit) else d for _, d in rest]
