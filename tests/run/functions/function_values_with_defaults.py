from collections.abc import Callable
from typing import TypeVar

from typethon import own

T = TypeVar("T")


def applied(f: Callable[[int], str], n: int) -> str:
    return f(n)


def kept(f: Callable[[int], str] | None = None) -> str:
    return "none" if f is None else f(7)


def mapped(f: Callable[[int], T], xs: list[int]) -> list[T]:
    return [f(x) for x in xs]


def text(n: int, *, multiline: bool = False, sign: str = "+") -> str:
    return f"{sign}{n}{'!' if multiline else ''}"


def padded(n: int, width: int = 4, fill: str = ".") -> str:
    return str(n).rjust(width, fill)


def counted(n: int, *rest: int, start: int = 100) -> int:
    return n + start + len(rest)


def labelled(n: int, label: own[str] = "n") -> str:
    return label + str(n)


def main() -> None:
    print(applied(text, 1), applied(padded, 2), applied(labelled, 3))
    print(kept(text), kept(padded), kept())
    print(mapped(text, [1, 2]), mapped(padded, [3]), mapped(counted, [4, 5]))
    mark = "#"

    def marked(n: int, times: int = 2) -> str:
        return mark * times + str(n)

    print(applied(marked, 5), mapped(marked, [6]))
    f: Callable[[int], str] = padded
    print(f(8))
    table: dict[str, Callable[[int], str]] = {"text": text, "padded": padded}
    print(table["text"](1), table["padded"](1))
    both: Callable[[int, int], str] = padded
    print(both(9, 3))


if __name__ == "__main__":
    main()
