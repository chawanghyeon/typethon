from dataclasses import dataclass

from typethon.middle.types import INT, STR, Type


@dataclass(frozen=True)
class Limit:
    c: str
    low: int
    high: int
    below: str
    above: str
    error: str = "OverflowError"


@dataclass(frozen=True)
class Limited:
    type: Type
    limit: Limit


@dataclass(frozen=True)
class Passed:
    type: Type


@dataclass(frozen=True)
class Kept:
    type: Type


@dataclass(frozen=True)
class Waits:
    type: Type


Param = Type | Limited | Passed | Kept
Result = Type | Waits
AS_SYSTEM = Passed(STR)
LEAST, MOST, WORDS = -(2**31), 2**31 - 1, 2**32 - 1
TOO_LARGE = "Python int too large to convert to C int"
NO_USER, NO_GROUP = "uid is less than minimum", "gid is less than minimum"
C_INT = Limit("int", LEAST, MOST, TOO_LARGE, TOO_LARGE)
SIGNED = Limit("int", LEAST, MOST, "signed integer is less than minimum", "signed integer is greater than maximum")
USER = Limit("uid_t", -1, WORDS, NO_USER, NO_USER)
GROUP = Limit("gid_t", -1, WORDS, NO_GROUP, NO_GROUP)
AS_INT, AS_SIGNED = Limited(INT, C_INT), Limited(INT, SIGNED)
AS_USER, AS_GROUP = Limited(INT, USER), Limited(INT, GROUP)
AS_WORD = Limited(INT, Limit("uint32_t", 0, WORDS, TOO_LARGE, TOO_LARGE))


def port_of(caller: str) -> Limited:
    refused = f"{caller}(): port must be 0-65535."
    return Limited(INT, Limit("uint16_t", 0, 65535, refused, refused))
