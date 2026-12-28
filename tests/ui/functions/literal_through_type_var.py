from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, Literal, NewType, TypeVar

from typethon import inout, own

T = TypeVar("T")
Kind = Literal["a", "b"]
UserId = NewType("UserId", int)


@dataclass
class Rule(Generic[T]):
    test: Callable[[T], int]
    value: T


def push(xs: inout[list[T]], x: own[T]) -> None:
    xs.append(x)


def applied(f: Callable[[T], int], x: T) -> int:
    return f(x)


def rank(kind: Kind) -> int:
    match kind:
        case "a":
            return 1
        case "b":
            return 2


def plain(kinds: inout[list[Kind]], text: str) -> None:
    push(kinds, text)


def constant(kinds: inout[list[Kind]]) -> None:
    push(kinds, "c")


def called(text: str) -> int:
    return applied(rank, text)


def numbered(ids: inout[list[UserId]], number: int) -> None:
    push(ids, number)


def held(text: str) -> int:
    rule = Rule(rank, text)
    return rule.test(rule.value)


def main() -> None:
    kinds: list[Kind] = ["a"]
    plain(kinds, "Z".lower())
    constant(kinds)
    ids = [UserId(1)]
    numbered(ids, 2)
    print(kinds, ids, called("z"), held("z"))


if __name__ == "__main__":
    main()
