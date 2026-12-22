from dataclasses import dataclass


@dataclass(frozen=True)
class Inner:
    n: int


@dataclass
class Outer:
    inner: Inner
    count: int


@dataclass(frozen=True)
class Holder:
    outer: Outer


def main() -> None:
    h = Holder(Outer(Inner(1), 2))
    h.outer.count = 3
    o = Outer(Inner(1), 2)
    o.inner.n = 5
    o.count = 4


if __name__ == "__main__":
    main()
