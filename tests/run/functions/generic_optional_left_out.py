from typing import TypeVar

T = TypeVar("T")


def first(xs: list[T], other: T | None = None) -> int:
    return len(xs) if other is None else 0


def rest(xs: list[T], other: list[T] | None = None) -> int:
    return len(xs) if other is None else len(other)


def main() -> None:
    print(first([1, 2, 3]), first([1, 2, 3], 4), first(["a"], None), rest([1]), rest([1], [1, 2]))


if __name__ == "__main__":
    main()
