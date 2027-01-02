from collections.abc import Callable, Iterable
from typing import TypeVar

T = TypeVar("T")


def found(at: int) -> int | str | None:
    return "A" if at == 0 else at


def told(at: int) -> str:
    value = found(at)
    if value == "A" or value == "B":
        again = value
        print(again, value, sep="-")
        return f"with {again}{value!r}"
    return "none"


def kinds(make: Callable[[str], T], text: str, more: Iterable[T] = ()) -> list[T]:
    return [make(text)] + [one for one in more]


def shown(call: Callable[[int], int]) -> None:
    print(type(call).__name__, call(2))


def main() -> None:
    print(told(0), told(1))
    print(kinds(int, "4"), kinds(float, "4", [2.5]), kinds(int, "1", range(3)))
    shown(lambda x: x * 2)


if __name__ == "__main__":
    main()
