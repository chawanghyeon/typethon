from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")


@dataclass
class Point:
    x: int


def shown(x: T | None) -> str:
    return "" if x is None else str(x)


def first(xs: list[T], other: T | None = None) -> str:
    return shown(other) if other is not None else str(len(xs))


def main() -> None:
    p, q = Point(1), Point(2)
    for t in [True, False]:
        print(shown("yes" if t else "no"), shown(1 if t else 2), shown(None if t else 2.5), shown(p if t else q))
        word = "long " * 9
        print(shown(word if t else word.upper()), shown((1, "a") if t else (2, word)), shown([1] if t else [2, 3]))
        print(first([1, 2], 5 if t else 6), first(["a"], word if t else "b" + word))
    print(p, q)


if __name__ == "__main__":
    main()
