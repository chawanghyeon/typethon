from collections.abc import Iterator


def total(xs: list[int] = [], d: dict[str, int] = {}, s: set[int] = set()) -> int:
    return sum(xs) + len(d) + len(s)


def items(xs: list[int] = []) -> Iterator[int]:
    yield 0
    for x in xs:
        yield x


def maybe(xs: list[int] | None = []) -> int:
    return -1 if xs is None else len(xs)


class A:
    def __init__(self, names: list[str] = []) -> None:
        self.names: list[str] = names.copy()


def main() -> None:
    print(total(), total([1]), total(s={3}), maybe(), maybe(None))
    print(list(items()), list(items([4])), A().names, A(["x"]).names)
    a = A()
    a.names.append("y")
    print(a.names, A().names)


if __name__ == "__main__":
    main()
