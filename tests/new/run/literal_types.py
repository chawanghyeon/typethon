from dataclasses import dataclass
from typing import Literal, NewType

Mode = Literal["r", "w"]
UserId = NewType("UserId", int)

MODES: list[Mode] = ["r", "w"]


@dataclass
class File:
    name: str
    mode: Mode = "r"
    owner: UserId | None = None


@dataclass(frozen=True)
class Account:
    name: str


def find(name: str) -> Account | Literal[False]:
    return Account(name) if name else False


def cost(mode: Mode) -> int:
    match mode:
        case "r":
            return 1
        case "w":
            return 2


def parsed(text: str) -> Mode | None:
    if text in ("r", "w"):
        return text
    return None


def owned(ids: list[UserId]) -> UserId:
    return UserId(sum(ids))


def main() -> None:
    for word in [1, 2]:
        print(word)
    for word in ["r", "x"]:
        print(parsed(word))
    known: frozenset[Mode] = frozenset({"r"})
    print(known, cost("w"), [cost(mode) for mode in MODES])
    file = File("a", "w", UserId(4))
    print(file, owned([UserId(1), UserId(2)]) + 1)
    found = find("ann")
    if found:
        print(found.name)
    print(find(""))


if __name__ == "__main__":
    main()
