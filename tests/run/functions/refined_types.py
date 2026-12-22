from dataclasses import dataclass
from enum import Enum, IntEnum, StrEnum, auto
from typing import Annotated, Literal, NewType, TypeAlias

Mode = Literal["r", "w", "a"]
Size: TypeAlias = Literal[1, 2, 4]
UserId = NewType("UserId", int)
Name = NewType("Name", str)
ROOT = UserId(1 + 2)
Ids = list[UserId]
Maybe = int | None
Count = Annotated[int, "more than zero", 3]


class Color(StrEnum):
    RED = auto()
    DARK_BLUE = auto()


class Level(IntEnum):
    LOW = 1
    HIGH = 10


class Kind(str, Enum):  # noqa: UP042
    CAT = "cat"
    DOG = "dog"


@dataclass
class File:
    name: str
    mode: Mode = "r"
    size: Size = 4
    owner: UserId = ROOT


def opened(name: str, mode: Mode = "r") -> File:
    if mode == "r":
        return File(name)
    elif mode == "w":
        return File(name, mode, 1)
    return File(name, "a", 2, UserId(len(name)))


def described(mode: Mode) -> str:
    match mode:
        case "r":
            return "read"
        case "w" | "a":
            return "write"


def pick(flag: bool) -> Mode:
    m: Mode = "w" if flag else "a"
    if flag:
        m = "r"
    return m


def greet(name: str, kind: str) -> str:
    return f"{name}:{kind}".upper()


def total(ids: Ids, extra: Maybe = None) -> int:
    t = 0
    for i in ids:
        t += i
    return t + (extra if extra is not None else 0)


def main() -> None:
    for m in ["r", "w", "a"]:
        print(m)
    modes: list[Mode] = ["r", "w", "a"]
    for m in modes:
        print(opened("f", m), described(m), pick(m == "r"))
    ids: Ids = [UserId(1), UserId(2)]
    ids.append(UserId(5))
    print(ids, total(ids), total(ids, 4), max(ids), UserId(4) + 1, sum(ids))
    n = Name("bob")
    print(n, n.upper(), len(n), greet(n, Kind.DOG.value), {n: 1}, [n])
    print(Color.RED, Color.DARK_BLUE, f"{Color.RED!r} {Color.RED}", Color("red"), Color.RED == "red", str(Color.RED))
    print(
        Level.LOW,
        Level.HIGH + 1,
        Level.HIGH > 5,
        Level.LOW == 1,
        Level.LOW < Level.HIGH,
        Level.LOW + Level.HIGH,
        "red" == Color.RED,
        Color.RED + "x",
        Color.RED in ["red", "x"],
        f"{Level.LOW:03}",
        [Level.LOW],
        Level(10),
    )
    print(Kind.CAT, [Kind.CAT], Kind.CAT == "cat", Kind.CAT.value, greet(Color.RED, Color.DARK_BLUE))
    by: dict[Mode, int] = {"r": 1}
    by["w"] = 2
    print(by, "a" in by, by["r"])
    c: Count = 5
    c += Level.HIGH
    c -= 2 * Level.HIGH
    text = "<"
    text += Color.RED
    print(c + 1, text, f"{Color.RED:>5}|{Level.HIGH!s:>4}|{Level.HIGH:>4}|{Kind.CAT!s:>9}")


if __name__ == "__main__":
    main()
