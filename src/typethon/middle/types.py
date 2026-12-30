import ast
from collections.abc import Callable, Container, Mapping
from dataclasses import astuple, dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum
from types import UnionType
from typing import TypeGuard, TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import LOST_TYPE, Applicability, CompileError, Edit, Fix, error_at, help_only, replaced
from typethon.middle.exceptions import Exceptions, ancestors
from typethon.syntax.astutil import source_text, stands_for
from typethon.syntax.expressions import leaves


@dataclass(frozen=True)
class Prim:
    name: str


@dataclass(frozen=True, eq=False)
class BasedT(Prim):
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Prim) and other.name == self.name

    def __hash__(self) -> int:
        return hash((self.name,))


@dataclass(frozen=True, eq=False)
class NeverT(BasedT):
    pass


@dataclass(frozen=True, eq=False)
class RefinedT(BasedT):
    pass


@dataclass(frozen=True, eq=False)
class LitT(RefinedT):
    values: tuple[int | str, ...]


@dataclass(frozen=True, eq=False)
class NewT(RefinedT):
    label: str
    twin: "PythonTwin | None" = None


@dataclass(frozen=True, eq=False)
class EitherT(NewT):
    covers: str = ""


@dataclass(frozen=True, eq=False)
class FormatT(RefinedT):
    label: str


Step = tuple["Type", str]


Bound = int | float | Decimal | date | timedelta


@dataclass(frozen=True)
class JsonRules:
    header: str
    limits: tuple[str, ...] = ()
    check: Callable[[Mapping[str, Bound | None]], str] | None = None
    read: str = ""
    write: str = ""
    bounds: tuple[type, ...] = (int, float)


@dataclass(frozen=True)
class OpaqueRules:
    c: str = ""
    fields: Mapping[str, "Type"] = field(default_factory=dict)
    number: bool = False
    summed: bool = False
    falsy: bool = False
    binary: Callable[[ast.operator, "Type", "Type"], Step | None] | None = None
    advice: str = ""
    unary: Callable[[ast.unaryop], Step | None] = lambda op: None
    ordered: bool = True
    meets: tuple["Type", ...] = ()
    order: Callable[[str, "Type", "Type", str, str], str | None] = lambda op, left, right, a, b: None
    fallible: Mapping[str, str] = field(default_factory=dict)
    conversion: Callable[[str, tuple["Type", ...]], Step | None] = lambda name, others: None
    attributes: Mapping[str, Step] = field(default_factory=dict)
    properties: Mapping[str, str] = field(default_factory=dict)
    holds: str = ""
    qualified: str = ""
    shown: str | None = None
    formatter: str = ""
    json: JsonRules | None = None
    outside: tuple[str, str] | None = None
    twin: "PythonTwin | None" = None
    bases: Mapping["Type", str] = field(default_factory=dict)
    above: tuple[str, ...] = ()
    narrowed: Mapping["Type", str] = field(default_factory=dict)
    open: str = ""
    sequence: bool = False


@dataclass(frozen=True, eq=False)
class OpaqueT(BasedT):
    rules: OpaqueRules


@dataclass(frozen=True, eq=False)
class ValueT(OpaqueT):
    pass


@dataclass(frozen=True)
class ListT:
    elem: "Type"


@dataclass(frozen=True)
class VarTupleT(ListT):
    pass


@dataclass(frozen=True)
class DictT:
    key: "Type"
    value: "Type"


@dataclass(frozen=True)
class SetT:
    elem: "Type"


@dataclass(frozen=True)
class FrozenSetT(SetT):
    pass


@dataclass(frozen=True)
class NumberMethods:
    hash: str
    add: str
    equals_int: str
    equals_float: str


@dataclass(frozen=True)
class PythonTwin:
    module: str
    name: str
    header: str = ""
    fits: str = ""
    shown: str = ""
    literal: str = ""
    changes: bool = False
    text_class: str = ""
    base: bool = False


OUTSIDE = "$outside"
COPY_RAISES = "raises TypeError in CPython"
COPY_PARTS = "makes one with a state of its own in CPython, and typethon has no such copy"


@dataclass(frozen=True)
class ClassRules:
    handle: bool = False
    uncopied: str = ""
    twin: PythonTwin | None = None
    lends: bool = False
    number: NumberMethods | None = None
    key: str = ""
    reads_as: str = ""
    listed: str = ""
    outside: str = ""
    renumbered: str = ""
    keeps_tasks: bool = False

    @property
    def called_from_c(self) -> tuple[str, ...]:
        return (self.key, *(astuple(self.number) if self.number is not None else ()))


@dataclass(frozen=True)
class ClassT:
    name: str
    rules: ClassRules = field(default=ClassRules(), compare=False, repr=False)


@dataclass(frozen=True)
class ParamT(ClassT):
    pass


@dataclass(frozen=True)
class DynT:
    name: str


@dataclass(frozen=True)
class EnumT:
    name: str
    mixin: str = ""


@dataclass(frozen=True)
class OptT:
    inner: "Type"


@dataclass(frozen=True)
class TupleT:
    elems: tuple["Type", ...]


@dataclass(frozen=True)
class NamedT(TupleT):
    name: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class UnionT:
    members: tuple["Type", ...]
    written: tuple["Type", ...] = field(default=(), compare=False, repr=False)
    told_by: str = field(default="", compare=False, repr=False)

    def declared(self) -> tuple["Type", ...]:
        return self.written or self.members


@dataclass(frozen=True)
class IterT:
    func: str
    item: "Type"
    result: "Type" = Prim("None")


@dataclass(frozen=True)
class AsyncIterT(IterT):
    pass


@dataclass(frozen=True)
class CoroT:
    func: str
    result: "Type"
    parts: tuple["Type", ...] = ()
    boxed: bool = False
    native: str = ""
    framed: bool = False

    @property
    def builtin(self) -> bool:
        return bool(self.native)


@dataclass(frozen=True)
class TaskT:
    result: "Type"


@dataclass(frozen=True)
class FnT:
    params: tuple["Type", ...]
    ret: "Type"
    changing: tuple["Mode | None", ...] = ()

    @property
    def modes(self) -> list["Mode"]:
        return [mode or Mode.READ for mode in self.changing or [None] * len(self.params)]

    @property
    def taken(self) -> list[tuple["Type", "Mode"]]:
        return list(zip(self.params, self.modes, strict=True))


@dataclass(frozen=True)
class ClosureT:
    func: str
    sig: FnT


@dataclass(frozen=True)
class BoxFnT:
    sig: FnT


Type = (
    Prim
    | ListT
    | DictT
    | SetT
    | ClassT
    | DynT
    | EnumT
    | OptT
    | TupleT
    | UnionT
    | IterT
    | CoroT
    | TaskT
    | FnT
    | ClosureT
    | BoxFnT
)
Leaf = Type | type[EnumT] | type[ClosureT] | type[ParamT] | type[BoxFnT] | type[OpaqueT]

INT = Prim("int")
FLOAT = Prim("float")
BOOL = Prim("bool")
ALWAYS_NONE = OptT(BOOL)
STR = Prim("str")
BYTES = Prim("bytes")
NONE = Prim("None")
NEVER = NeverT("None")
SLEEP = CoroT("$future_sleep", NONE, native="Asleep")
CALL_FUTURE = "$future_call"
EXCEPTION = Prim("exception")
EXIT_CODE = OptT(UnionT((INT, STR)))
FILE = Prim("file")
BFILE = Prim("bfile")
CATCH_ALL = "$any"
TASK_RESULT, TASK_ERROR = "$task_result", "$task_error"
BASE_GROUP = "BaseExceptionGroup"
GROUPS = ("ExceptionGroup", BASE_GROUP)
GROUP_OPEN, GROUP_TAKE, GROUP_KEEP, GROUP_CLOSE = "$group_open", "$group_take", "$group_keep", "$group_close"
GROUP_MADE, GROUP_HALF = "$group_made", "$group_half"
INFERRED = Prim("the type its body gives")
LOST = Prim(LOST_TYPE)

PRIMS = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR, "bytes": BYTES}
JSON_VALUE = "JsonValue"
WIDENED, NUMBER, REBASED, OPENED = "$widened", "$number", "$rebased", "$opened"
TO_ANY, FROM_ANY = "$to_any", "$from_any"
OPEN_ANY, KEEP_ANY, LOOSEN_ANY = "$open_any", "$keep_any", "$loosen_any"
CHANGED_KIND = "the value was given another type after an earlier test ruled that type out"
JSON_TWIN = PythonTwin(
    "typing",
    "Any",
    header="json/python.h",
    fits="tt_py_is_json({o})",
    shown="a JSON value",
    literal="{{.f_$tree = tt_py_json_constant({text})}}",
    base=True,
)
JSONV = ClassT(JSON_VALUE, ClassRules(twin=JSON_TWIN))
PARAMETER = "$"
SHOWN_AS: dict[Type, str] = {JSONV: "Any", EXCEPTION: "Exception", FILE: "TextIO", BFILE: "BinaryIO"}
TYPED_FIRST = help_only("give the values a type first, which checks each one, as `names: list[str] = value`")
JSON_CONTAINERS: dict[str, Type] = {"dict": DictT(STR, JSONV), "list": ListT(JSONV)}
FALSE = LitT("bool", (False,))
SCALARS = (INT, FLOAT, BOOL, STR)
TEXTS = (STR, BYTES)
NUMBERS = (INT, FLOAT)
KEYS: tuple[Leaf, ...] = (INT, STR, BYTES, BOOL, OpaqueT, EnumT, ParamT)
VALUES: tuple[Leaf, ...] = (*SCALARS, BYTES, OpaqueT, EXCEPTION, EnumT)
HANDLES: tuple[Leaf, ...] = (*VALUES, BoxFnT)
ORDERED: tuple[Leaf, ...] = (*SCALARS, BYTES, OpaqueT)


OF_LIBRARY = "a number, id, date or time of the standard library"


def prim_names(kinds: tuple[Leaf, ...]) -> str:
    return ", ".join(name for name, t in PRIMS.items() if t in kinds)


ORDER_KINDS = f"{prim_names(ORDERED)}, {OF_LIBRARY}, or a list or tuple of them"
KEY_KINDS = f"{prim_names(KEYS)}, {OF_LIBRARY}, an enum, or a tuple, frozenset or union of them"


Fields = dict[str, dict[str, Type]]
INT_MIN = -(2**63)
INT_MAX = 2**63 - 1


def leaves_64_bits(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and not INT_MIN <= value <= INT_MAX


class Mode(Enum):
    READ = "read"
    INOUT = "inout"
    OWN = "own"


class Kind(Enum):
    RETURN = "return place"
    TEMP = "temporary"
    LOCAL = "local"
    READ = "read parameter"
    CAPTURE = "captured variable"
    INOUT = "inout parameter"
    OWN = "own parameter"
    LOOP = "loop variable"
    ITER = "loop iterator"
    BORROW = "borrowing variable"
    VIEW = "list of borrowed items"
    GATHER = "list gathering borrowed items"
    UPDATE = "augmented assignment target"
    INDEXED = "indexed item"
    NAMED = "item found by name"
    GLOBAL = "module value"
    CAUGHT = "caught exception"
    ABSENT = "None given to a function"


def embedded(t: Type) -> list[Type]:
    if isinstance(t, OptT):
        return [t.inner]
    if isinstance(t, TupleT):
        return list(t.elems)
    if isinstance(t, UnionT):
        return list(t.members)
    return []


def dict_fields(t: DictT) -> dict[str, ListT]:
    return {"keys": ListT(t.key), "vals": ListT(t.value), "gone": ListT(BOOL)}


def components(t: Type) -> list[Type]:
    if isinstance(t, ListT | SetT):
        return [t.elem]
    if isinstance(t, DictT):
        return [t.key, t.value]
    if isinstance(t, BoxFnT):
        return [*t.sig.params, t.sig.ret]
    return [t.result] if isinstance(t, CoroT) and t.func == CALL_FUTURE else embedded(t)


def has_error(t: Type) -> bool:
    if isinstance(t, FnT | ClosureT):
        sig = t.sig if isinstance(t, ClosureT) else t
        return any(map(has_error, [*sig.params, sig.ret]))
    return t == LOST or any(map(has_error, components(t)))


def held_function(t: Type) -> Type:
    return BoxFnT(t) if isinstance(t, FnT) else t


def made_of(t: Type, leaves: tuple[Leaf, ...], through: type | UnionType) -> bool:
    if isinstance(t, through):
        return all(made_of(c, leaves, through) for c in components(t))
    if isinstance(t, ClassT) and leaves is HANDLES and t.rules.handle:
        return True
    if isinstance(t, ClassT) and leaves is KEYS and (class_number(t) or t.rules.key != ""):
        return True
    if isinstance(t, EnumT) and leaves is ORDERED:
        return t.mixin != ""
    return any(isinstance(t, leaf) if isinstance(leaf, type) else t == leaf for leaf in leaves)


def undecided(t: Type) -> bool:
    return isinstance(t, ParamT) or any(undecided(c) for c in components(t))


def immutable(t: Type) -> bool:
    return made_of(t, HANDLES, OptT | TupleT | VarTupleT | UnionT | FrozenSetT)


def holds_int_or_bool(t: Type) -> bool:
    if isinstance(t, UnionT) and {INT, BOOL} <= {plain(m) for m in t.members}:
        return True
    return any(map(holds_int_or_bool, components(t)))


def hashable(t: Type) -> bool:
    return made_of(t, KEYS, OptT | TupleT | VarTupleT | UnionT | FrozenSetT) and not holds_int_or_bool(t)


def searchable(t: Type) -> bool:
    return made_of(t, KEYS, ListT | OptT | TupleT | UnionT | FrozenSetT)


def named_fields(t: Type) -> Mapping[str, Type]:
    if isinstance(t, NamedT):
        return dict(zip(t.names, t.elems, strict=True))
    return t.rules.fields if isinstance(t, OpaqueT) else {}


def parts_of(t: Type) -> tuple[Type, ...]:
    return t.elems if isinstance(t, TupleT) else tuple(named_fields(t).values())


def of_any_length(t: Type | None) -> TypeGuard[ListT | VarTupleT]:
    return isinstance(t, ListT | VarTupleT)


def parted(t: Type) -> bool:
    return isinstance(t, TupleT) or is_record(t)


def sequenced(t: Type) -> bool:
    return isinstance(t, TupleT) or (isinstance(t, OpaqueT) and t.rules.sequence)


def is_record(t: Type) -> TypeGuard[OpaqueT]:
    return isinstance(t, OpaqueT) and bool(t.rules.fields)


def ordered(t: Type) -> bool:
    return made_of(t, ORDERED, ListT | TupleT) and not (isinstance(t, OpaqueT) and not t.rules.ordered)


def ordered_by(t: Type, own: Callable[[str], bool]) -> bool:
    if isinstance(t, ListT | TupleT):
        return all(ordered_by(part, own) for part in components(t))
    return ordered(t) or (isinstance(t, ClassT) and own(t.name))


def shares(item: Type) -> bool:
    return not immutable(item)


Held = TypeVar("Held")


def without_none(found: Mapping[str, Held | None]) -> dict[str, Held]:
    return {key: value for key, value in found.items() if value is not None}


def lendable_type(item: Type) -> bool:
    return shares(item) and not isinstance(item, OptT)


def holds_views(t: Type) -> bool:
    if type(t) is ListT:
        return lendable_type(t.elem)
    if isinstance(t, DictT):
        return lendable_type(t.value)
    return type(t) is TupleT and any(map(holds_views, t.elems))


def alike_parts(a: Type, b: Type) -> list[tuple[Type, Type]] | None:
    first, second = components(a), components(b)
    return list(zip(first, second, strict=True)) if type(a) is type(b) and len(first) == len(second) else None


def shared_items(t: Type) -> list[Type]:
    return [item for item in components(t) if shares(item)]


def kept_nothing(node: ast.AST, edits: tuple[Edit, ...] = ()) -> CompileError:
    advice = "write the call on a line of its own, and read what it changes after it"
    fix = Fix(advice, Applicability.UNSAFE if edits else Applicability.DISPLAY, edits)
    message = "this call returns None and has no value to store"
    return error_at(node, Code.INVALID_ASSIGNMENT, message, fix if isinstance(stands_for(node), ast.Call) else None)


def stored(t: Type, node: ast.AST) -> Type:
    if t == NONE:
        raise kept_nothing(node)
    return t


def item_type(t: Type) -> Type | None:
    if isinstance(t, ListT | SetT):
        return t.elem
    if isinstance(t, DictT):
        return t.key
    return STR if t == STR else INT if t == BYTES else None


def repeated_item(t: Type) -> Type | None:
    same = isinstance(t, TupleT) and len(set(t.elems)) == 1 and immutable(t.elems[0])
    return t.elems[0] if isinstance(t, TupleT) and same else None


def shown_key(t: Type) -> str:
    return f"{show(t)}, where CPython takes 1 and True as one key" if holds_int_or_bool(t) else show(t)


def set_type(elem: Type, node: ast.AST, fix: Fix | None = None) -> SetT:
    if not hashable(elem):
        message = f"set items must be {KEY_KINDS}, got {shown_key(elem)}"
        raise error_at(node, Code.INVALID_KEY_TYPE, message, fix or (TYPED_FIRST if elem == JSONV else None))
    return SetT(elem)


def frozenset_type(elem: Type, node: ast.AST) -> FrozenSetT:
    set_type(elem, node)
    return FrozenSetT(elem)


def dict_type(key: Type, value: Type, node: ast.AST) -> DictT:
    if not hashable(key):
        raise error_at(node, Code.INVALID_KEY_TYPE, f"dict keys must be {KEY_KINDS}, got {shown_key(key)}")
    return DictT(key, value)


def copy_call(t: Type, text: str) -> str:
    if t == STR:
        return f"str({text})"
    if t == BYTES:
        return f"bytes({text})"
    if isinstance(t, ListT | DictT | SetT) and not shared_items(t):
        return f"{text}.copy()"
    return f"copy.deepcopy({text})"


def sized(t: Type) -> bool:
    return t in TEXTS or isinstance(t, ListT | DictT | SetT | TupleT)


def opaque_rules(left: Type, right: Type) -> OpaqueRules | None:
    return next((t.rules for t in (left, right) if isinstance(t, OpaqueT)), None)


def combined_by(rules: OpaqueRules | None, op: ast.operator, left: Type, right: Type) -> Step | None:
    return None if rules is None or rules.binary is None else rules.binary(op, left, right)


def opaque_number(t: Type) -> TypeGuard[OpaqueT]:
    return isinstance(t, OpaqueT) and t.rules.number


def class_number(t: Type) -> TypeGuard[ClassT]:
    return isinstance(t, ClassT) and t.rules.number is not None


def library_number(t: Type) -> TypeGuard[OpaqueT | ClassT]:
    return opaque_number(t) or class_number(t)


def summed(t: Type) -> bool:
    return library_number(t) or (isinstance(t, OpaqueT) and t.rules.summed)


def extreme_item(t: Type) -> bool:
    return library_number(t) or (ordered(t) and immutable(t))


def equal_number(t: Type) -> bool:
    return plain(t) in (INT, FLOAT, BOOL) or library_number(t)


def zero_is_false(t: Type) -> bool:
    return t in NUMBERS or (isinstance(t, OpaqueT) and (t.rules.number or t.rules.falsy))


def falsy_when_empty(t: Type) -> bool:
    return zero_is_false(t) or t == BOOL or sized(t)


def may_be_empty(t: Type) -> bool:
    return any(map(falsy_when_empty, t.members)) if isinstance(t, UnionT) else falsy_when_empty(t)


def is_copy(t: Type) -> bool:
    return made_of(t, (INT, FLOAT, BOOL, ValueT, EnumT, ClosureT), OptT | TupleT | UnionT)


def lent_empty(t: Type) -> bool:
    return isinstance(t, OptT) and not is_copy(t.inner)


def holds_loans(t: Type) -> bool:
    return isinstance(t, IterT | ClosureT | CoroT) or (isinstance(t, ClassT) and t.rules.lends)


def listed_item(t: Type, listed: bool = True) -> Type:
    return t.elem if listed and isinstance(t, ListT) else t


def or_none(t: Type) -> OptT:
    return t if isinstance(t, OptT) else OptT(t)


def present(t: Type | None) -> Type | None:
    return t.inner if isinstance(t, OptT) else t


def required_type(t: Type) -> Type:
    return t.inner if isinstance(t, OptT) else t


Named = Prim | ClassT | DynT | EnumT | NamedT


def diverges(t: Type | None) -> bool:
    if isinstance(t, ClosureT | BoxFnT):
        t = t.sig
    ended = t.ret if isinstance(t, FnT) else t.result if isinstance(t, CoroT) else t
    return isinstance(ended, NeverT)


def may_return(sig: FnT) -> FnT:
    return replace(sig, ret=NONE) if diverges(sig) else sig


def shown_name(t: Named) -> str:
    if isinstance(t, LitT):
        return f"Literal[{', '.join(map(repr, t.values))}]"
    if isinstance(t, NeverT):
        return "NoReturn"
    if t in SHOWN_AS:
        return SHOWN_AS[t]
    if isinstance(t, ParamT):
        return t.name.partition(PARAMETER)[0]
    return t.label if isinstance(t, NewT) else t.name.removesuffix(PARAMETER)


def joined_literal(a: LitT, b: LitT) -> LitT:
    return LitT(a.name, tuple(dict.fromkeys((*a.values, *b.values))))


def plain(t: Type) -> Type:
    return PRIMS[t.name] if isinstance(t, RefinedT) else t


def refinements(t: Type) -> list[LitT | NewT]:
    found = [t] if isinstance(t, LitT | NewT) else []
    return [*found, *(r for part in components(held_function(t)) for r in refinements(part))]


def formats(t: Type) -> list[FormatT]:
    found = [t] if isinstance(t, FormatT) else []
    return [*found, *(r for part in components(t) for r in formats(part))]


def refused(e: ast.expr, t: Type, want: LitT) -> str:
    given = repr(e.value) if isinstance(e, ast.Constant) else show(t)
    return f"{given} is not known to be one of the values of {show(want)}"


def wrapped_as(e: ast.expr, t: Type, want: NewT) -> Fix:
    if isinstance(t, NewT) or not isinstance(e, ast.Name | ast.Attribute | ast.Call | ast.Subscript | ast.Constant):
        return help_only(f"write `{want.label}(...)` around the value")
    text = f"{want.label}({source_text(e)})"
    needs = () if want.twin is None else ((want.twin.module, want.twin.name),)
    return Fix(f"make it one: `{text}`", Applicability.UNSAFE, (replaced(e, text),), needs)


def admitted(e: ast.expr, t: Type, want: RefinedT) -> Type:
    if isinstance(want, FormatT):
        return want
    if isinstance(want, NewT):
        if isinstance(t, NewT) and t.label == want.label:
            return want
        if isinstance(want, EitherT):
            return want
        raise error_at(
            e,
            Code.INVALID_ASSIGNMENT,
            f"{show(t)} is not a `{want.label}`, a type of its own over {want.name}",
            wrapped_as(e, t, want),
        )
    assert isinstance(want, LitT)
    if isinstance(t, LitT) and set(t.values) <= set(want.values):
        return want
    if isinstance(e, ast.Constant) and not isinstance(t, LitT) and e.value in want.values:
        return want
    raise error_at(
        e,
        Code.INVALID_ASSIGNMENT,
        refused(e, t, want),
        help_only(
            "write one of the values, or compare the value with them in `==` tests or a `match`, which narrow it"
        ),
    )


def is_false(t: Type) -> bool:
    return isinstance(t, LitT) and t.name == "bool" and t.values == (False,)


def json_native(t: Type) -> bool:
    if isinstance(t, UnionT) or type(t) is TupleT:
        return all(map(json_native, components(t)))
    if isinstance(t, Prim):
        return plain(t) in SCALARS
    if isinstance(t, ClassT):
        return t == JSONV
    if isinstance(t, DictT):
        return plain(t.key) == STR and json_native(t.value)
    if isinstance(t, OptT):
        return json_native(t.inner)
    return isinstance(t, ListT) and json_native(t.elem)


def json_shaped(t: Type, records: Container[str]) -> bool:
    if isinstance(t, EnumT) or (isinstance(t, OpaqueT) and t.rules.json is not None):
        return True
    if isinstance(t, DynT):
        return t.name in records
    if isinstance(t, Prim):
        return plain(t) in SCALARS or (parted(t) and all(json_shaped(part, records) for part in parts_of(t)))
    if isinstance(t, ClassT):
        return not isinstance(t, ParamT) and (t == JSONV or t.name in records)
    if isinstance(t, ListT | SetT | OptT | TupleT | UnionT | DictT):
        return all(json_shaped(c, records) for c in components(t)) and (not isinstance(t, DictT) or plain(t.key) == STR)
    return False


def members_of(t: Type) -> list[Type]:
    return list(t.members) if isinstance(t, UnionT) else [t]


def refined_slot(e: ast.expr, t: Type, expected: Type | None) -> Type:
    slot = present(expected)
    members = [] if slot is None else members_of(slot)
    want = next((m for m in members if isinstance(m, RefinedT) and isinstance(t, Prim) and m.name == t.name), None)
    return t if want is None else admitted(e, t, want)


def proven(got: Type, want: Type) -> bool:
    if isinstance(want, LitT):
        return isinstance(got, LitT) and set(got.values) <= set(want.values)
    return type(want) is not NewT or (isinstance(got, NewT) and got.label == want.label)


def fits(got: Type, want: Type, *, exact: bool = False) -> bool:
    given, taken = (t.sig if isinstance(t, BoxFnT) else t for t in (got, want))
    if isinstance(given, FnT) and isinstance(taken, FnT):
        pairs = zip(taken.taken, given.params, strict=False)
        params = all(fits(t, own, exact=exact or mode is Mode.INOUT) for (t, mode), own in pairs)
        return params and fits(given.ret, taken.ret, exact=exact)
    if got != want:
        return True
    if not proven(got, want) or (exact and not proven(want, got)):
        return False
    return all(fits(g, w, exact=exact) for g, w in zip(components(got), components(want), strict=False))


def misfit(e: ast.expr, t: Type, expected: Type | None, use: Mode = Mode.READ) -> Type | None:
    slots = [] if expected is None else [w for w in (expected, *members_of(required_type(expected))) if w == t]
    values = [leaf.value if isinstance(leaf, ast.Constant) else leaf for leaf in leaves(e)]
    if any(fits(t, w, exact=use is Mode.INOUT) or (isinstance(w, LitT) and {*values} <= {*w.values}) for w in slots):
        return None
    return slots[0] if slots else None


def show(t: Type) -> str:
    if isinstance(t, ListT):
        return f"tuple[{show(t.elem)}, ...]" if isinstance(t, VarTupleT) else f"list[{show(t.elem)}]"
    if isinstance(t, DictT):
        return f"dict[{show(t.key)}, {show(t.value)}]"
    if isinstance(t, SetT | IterT | FnT | ClosureT | BoxFnT | CoroT | TaskT):
        return shown_generic(t)
    if isinstance(t, OptT | UnionT):
        return " | ".join([*map(show, embedded(t)), *(["None"] if isinstance(t, OptT) else [])])
    if isinstance(t, TupleT) and not isinstance(t, NamedT):
        return f"tuple[{', '.join(show(e) for e in t.elems)}]"
    return shown_name(t)


def shown_generic(t: SetT | IterT | FnT | ClosureT | BoxFnT | CoroT | TaskT) -> str:
    if isinstance(t, ClosureT | BoxFnT):
        t = t.sig
    if isinstance(t, FnT):
        params = [show(p) if mode is Mode.READ else f"{mode.value}[{show(p)}]" for p, mode in t.taken]
        return f"Callable[[{', '.join(params)}], {show(t.ret)}]"
    if isinstance(t, SetT):
        return f"{'frozenset' if isinstance(t, FrozenSetT) else 'set'}[{show(t.elem)}]"
    if isinstance(t, CoroT | TaskT):
        made = ("Awaitable[" if t.func == CALL_FUTURE else "Coroutine[None, None, ") if isinstance(t, CoroT) else ""
        head = made or "asyncio.Task["
        return f"{head}{show(t.result)}]"
    if t.result != NONE:
        return f"Generator[{show(t.item)}, None, {show(t.result)}]"
    return f"{'AsyncIterator' if isinstance(t, AsyncIterT) else 'Iterator'}[{show(t.item)}]"


COMPOUND = ListT | DictT | SetT | OptT | TupleT | UnionT | ClassT | DynT
RUNTIME_CLASSES: dict[type, str] = {
    ListT: "list",
    DictT: "dict",
    SetT: "set",
    FrozenSetT: "frozenset",
    TupleT: "tuple",
    VarTupleT: "tuple",
}
BUILTIN_CLASSES = (*PRIMS, *RUNTIME_CLASSES.values())


def runtime_class(t: Type) -> str:
    return RUNTIME_CLASSES.get(type(t)) or getattr(t, "name", "")


def class_name(t: Type) -> str:
    if t == NONE:
        return "NoneType"
    if isinstance(t, AsyncIterT):
        return "async_generator"
    if isinstance(t, IterT):
        return "generator"
    if isinstance(t, FnT | ClosureT | BoxFnT):
        return "function"
    of_text = t.twin.text_class if isinstance(t, NewT) and t.twin is not None else ""
    return of_text or runtime_class(t).partition("[")[0]


def member_help(t: Type | None) -> Fix | None:
    if isinstance(t, OptT):
        return help_only("check `is not None` first")
    if not isinstance(t, UnionT):
        return None
    tests = " or ".join(f"`isinstance(..., {runtime_class(m)})`" for m in t.members)
    return help_only(f"test {tests} first, which narrows the value to that type")


def wrapped_by(t: Type, expected: Type | None) -> bool:
    if isinstance(expected, OptT):
        return t == expected.inner or wrapped_by(t, expected.inner)
    return isinstance(expected, UnionT) and t in expected.members


def variant_type(t: "OptT | UnionT", name: str) -> Type:
    if isinstance(t, OptT):
        return t.inner if name == "val" else BOOL
    return t.members[int(name[1:])] if name.startswith("m") else INT


def variant_fields(t: "UnionT") -> list[str]:
    return [f"m{i}" for i in range(len(t.members))]


def wrapping(wrap: Type | None, t: Type) -> list["UnionT"]:
    inner = wrap.inner if isinstance(wrap, OptT) else None
    return [inner] if isinstance(inner, UnionT) and inner != t else []


def member_for(cls: str, expected: Type | None) -> Type | None:
    t = present(expected)
    if not isinstance(t, UnionT):
        return t
    i = union_member(t, cls)
    return None if i is None else t.members[i]


def union_member(t: UnionT, cls: str) -> int | None:
    exact = [i for i, m in enumerate(t.members) if runtime_class(m) == cls]
    found = exact or [i for i, m in enumerate(t.members) if cls in runtime_lineage(m)]
    return found[0] if found else None


def runtime_lineage(t: Type) -> list[str]:
    if isinstance(t, OpaqueT):
        return [t.name, *t.rules.above]
    tuple_kind = isinstance(t, NamedT) or bool(named_fields(t))
    return [runtime_class(t), *(["int"] if t == BOOL else ["tuple"] if tuple_kind else [])]


def ambiguity(a: Type, b: Type, bases: dict[str, str]) -> tuple[str, str] | None:
    pair = {runtime_class(a), runtime_class(b)}
    if a == b:
        return f"{show(a)} appears twice in this type", "remove one"
    if len(pair) == 1:
        return f"an `isinstance` test cannot tell them apart, as both are `{runtime_class(a)}`", "keep one of them"
    if pair == {"int", "bool"} or (isinstance(a, OpaqueT) and isinstance(b, OpaqueT) and not opaque_number(a)):
        return None
    if library_number(a) and library_number(b):
        return "CPython takes a whole value of one as equal to the same value of the other", "convert one to the other"
    for sub, base in ((a, b), (b, a)):
        lineage = ancestors(sub.name, Exceptions(bases)) if isinstance(sub, ClassT | DynT) else runtime_lineage(sub)
        if runtime_class(base) in lineage[1:]:
            return f"every `{runtime_class(sub)}` is a `{runtime_class(base)}`", f"annotate `{runtime_class(base)}`"
    return None


def union_of(members: list[Type], node: ast.AST, bases: dict[str, str]) -> UnionT:
    for i, a in enumerate(members):
        for b in members[i + 1 :]:
            found = ambiguity(a, b, bases)
            if found is not None:
                problem, hint = found
                message = problem if a == b else f"a union cannot hold both {show(a)} and {show(b)}: {problem}"
                raise error_at(node, Code.INVALID_TYPE_FORM, message, help_only(hint))
    return UnionT(ordered_members(members), tuple(members))


def ordered_members(members: list[Type]) -> tuple[Type, ...]:
    numbers = iter([m for m in members if equal_number(m)])
    return tuple(next(numbers) if equal_number(m) else m for m in sorted(members, key=show))


def number_pairs(t: UnionT) -> list[tuple[int, int]]:
    numbers = [i for i, m in enumerate(t.members) if equal_number(m)]
    return [(i, j) for i in numbers for j in numbers if i != j]


def printable(t: Type) -> bool:
    return made_of(t, HANDLES, COMPOUND)
