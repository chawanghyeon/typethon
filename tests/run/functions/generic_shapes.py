from collections.abc import Iterator, Sequence
from typing import TypeVar

T = TypeVar("T")


def unused(x: T) -> T:
    return x


def each(xs: list[T]) -> Iterator[T]:
    yield from xs


def tagged(xs: Sequence[T], tag: str) -> list[str]:
    def label(x: T) -> str:
        return f"{tag}:{x}"

    return [label(x) for x in xs]


def twice(xs: list[T]) -> list[T]:
    out: list[T] = []
    for x in xs:
        out.append(x)
        out.append(x)
    return out


def main() -> None:
    print(sum(each([1, 2, 3])), [s for s in each(["a", "b"])])
    print(tagged([1, 2], "n"), tagged(("x",), "s"))
    print(twice([1, 2]), twice(["a"]))


if __name__ == "__main__":
    main()
