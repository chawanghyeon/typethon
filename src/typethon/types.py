from dataclasses import dataclass
from enum import Enum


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


def embedded(t: Type) -> list[Type]:
    if isinstance(t, OptT):
        return [t.inner]
    if isinstance(t, TupleT):
        return list(t.elems)
    return []


def immutable(t: Type) -> bool:
    if isinstance(t, OptT | TupleT):
        return all(immutable(e) for e in embedded(t))
    return t in (INT, FLOAT, BOOL, STR)


def copy_call(t: Type, text: str) -> str:
    if t == STR:
        return f"str({text})"
    if (isinstance(t, ListT) and immutable(t.elem)) or (isinstance(t, DictT) and immutable(t.value)):
        return f"{text}.copy()"
    return f"copy.deepcopy({text})"


def sized(t: Type) -> bool:
    return t == STR or isinstance(t, ListT | DictT)


def is_copy(t: Type) -> bool:
    if isinstance(t, OptT):
        return is_copy(t.inner)
    if isinstance(t, TupleT):
        return all(is_copy(e) for e in t.elems)
    return t in (INT, FLOAT, BOOL)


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
    if isinstance(t, ListT):
        return printable(t.elem)
    if isinstance(t, DictT):
        return printable(t.key) and printable(t.value)
    if isinstance(t, OptT):
        return printable(t.inner)
    if isinstance(t, TupleT):
        return all(printable(e) for e in t.elems)
    return t in (INT, FLOAT, BOOL, STR)
