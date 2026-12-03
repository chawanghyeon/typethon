from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class Prim:
    name: str


@dataclass(frozen=True)
class ListT:
    elem: "Type"


@dataclass(frozen=True)
class ClassT:
    name: str


Type = Prim | ListT | ClassT

INT = Prim("int")
FLOAT = Prim("float")
BOOL = Prim("bool")
STR = Prim("str")
NONE = Prim("None")

PRIMS = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR}


class Mode(Enum):
    READ = "read"
    INOUT = "inout"
    OWN = "own"


class Kind(Enum):
    LOCAL = "local"
    READ = "read parameter"
    INOUT = "inout parameter"
    OWN = "own parameter"
    LOOP = "loop variable"
    BORROW = "borrowing variable"


def is_copy(t: Type) -> bool:
    return t in (INT, FLOAT, BOOL)


def show(t: Type) -> str:
    if isinstance(t, ListT):
        return f"list[{show(t.elem)}]"
    return t.name


def printable(t: Type) -> bool:
    if isinstance(t, ListT):
        return printable(t.elem)
    return t in (INT, FLOAT, BOOL, STR)
