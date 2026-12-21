from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class P:
    n: int


def gen() -> Iterator[P]:
    yield P(2)
    yield P(1)


def main() -> None:
    ps = list(gen())
    ps[0].n = 5
    print(ps, max(gen(), key=lambda p: p.n), sorted(gen(), key=lambda p: p.n))


if __name__ == "__main__":
    main()
