from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class P:
    n: int


def ordered(d: dict[str, P]) -> None:
    print(sorted(d.values(), key=lambda p: p.n))


def largest(d: dict[str, P]) -> None:
    print(max(d.values(), key=lambda p: p.n))


def each(xs: list[P]) -> Iterator[P]:
    yield from xs


def main() -> None:
    ordered({"a": P(2)})
    largest({"a": P(2)})
    for p in each([P(1)]):
        print(p)


if __name__ == "__main__":
    main()
