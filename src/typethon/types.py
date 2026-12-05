from dataclasses import dataclass
from enum import Enum
from types import UnionType


@dataclass(frozen=True)
class Prim:
    name: str


@dataclass(frozen=True)
class ListT:
    elem: "Type"


@dataclass(frozen=True)
class DictT:
    key: "Type"
    value: "Type"


@dataclass(frozen=True)
class ClassT:
    name: str


@dataclass(frozen=True)
class OptT:
    inner: "Type"


@dataclass(frozen=True)
class TupleT:
    elems: tuple["Type", ...]


Type = Prim | ListT | DictT | ClassT | OptT | TupleT

INT = Prim("int")
FLOAT = Prim("float")
BOOL = Prim("bool")
STR = Prim("str")
NONE = Prim("None")

PRIMS = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR}
KEYS = (INT, STR, BOOL)


Fields = dict[str, dict[str, Type]]


class Mode(Enum):
    READ = "read"
    INOUT = "inout"
    OWN = "own"


class Kind(Enum):
    RETURN = "return place"
    TEMP = "temporary"
    LOCAL = "local"
    READ = "read parameter"
    INOUT = "inout parameter"
    OWN = "own parameter"
    LOOP = "loop variable"
    ITER = "loop iterator"
    BORROW = "borrowing variable"
    UPDATE = "augmented assignment target"


def embedded(t: Type) -> list[Type]:
    if isinstance(t, OptT):
        return [t.inner]
    if isinstance(t, TupleT):
        return list(t.elems)
    return []


def components(t: Type) -> list[Type]:
    if isinstance(t, ListT):
        return [t.elem]
    if isinstance(t, DictT):
        return [t.key, t.value]
    return embedded(t)


def made_of(t: Type, leaves: tuple[Type, ...], through: type | UnionType) -> bool:
    if isinstance(t, through):
        return all(made_of(c, leaves, through) for c in components(t))
    return t in leaves


def immutable(t: Type) -> bool:
    return made_of(t, (INT, FLOAT, BOOL, STR), OptT | TupleT)


def sortable(t: Type) -> bool:
    return made_of(t, KEYS, ListT | TupleT)


def ordered(t: Type) -> bool:
    return made_of(t, (INT, FLOAT, BOOL, STR), ListT | TupleT)


def copy_call(t: Type, text: str) -> str:
    if t == STR:
        return f"str({text})"
    if (isinstance(t, ListT) and immutable(t.elem)) or (isinstance(t, DictT) and immutable(t.value)):
        return f"{text}.copy()"
    return f"copy.deepcopy({text})"


def sized(t: Type) -> bool:
    return t == STR or isinstance(t, ListT | DictT | TupleT)


def is_copy(t: Type) -> bool:
    return made_of(t, (INT, FLOAT, BOOL), OptT | TupleT)


def show(t: Type) -> str:
    if isinstance(t, ListT):
        return f"list[{show(t.elem)}]"
    if isinstance(t, DictT):
        return f"dict[{show(t.key)}, {show(t.value)}]"
    if isinstance(t, OptT):
        return f"{show(t.inner)} | None"
    if isinstance(t, TupleT):
        return f"tuple[{', '.join(show(e) for e in t.elems)}]"
    return t.name


def printable(t: Type) -> bool:
    return made_of(t, (INT, FLOAT, BOOL, STR), ListT | DictT | OptT | TupleT | ClassT)
