from dataclasses import dataclass


class Money:  # noqa: PLW1641
    def __init__(self, cents: int, note: str) -> None:
        self.cents: int = cents
        self.note: str = note

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        return self.cents == other.cents

    def __repr__(self) -> str:
        return f"Money({self.cents})"


@dataclass
class Wallet:
    cash: Money
    spare: list[Money]


@dataclass
class Shape:  # noqa: PLW1641
    size: int
    tag: str

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Shape) and self.size == other.size


class Square(Shape):
    pass


def same(a: Shape, b: Shape) -> bool:
    return a == b


def main() -> None:
    a, b, c = Money(1, "x"), Money(1, "y"), Money(2, "z")
    print(a == b, a != b, a == c, a != c)
    items = [Money(1, "x"), Money(2, "z")]
    print(b in items, Money(3, "q") in items, c not in items, items.index(c), items.count(b))
    items.remove(b)
    print(items)
    print([Money(1, "p")] == [Money(1, "q")], [Money(1, "p")] == [Money(2, "p")])
    print(Wallet(Money(1, "x"), [Money(2, "a")]) == Wallet(Money(1, "y"), [Money(2, "b")]))
    maybe: Money | None = Money(1, "m")
    print(maybe == a, {"k": Money(4, "a")} == {"k": Money(4, "b")})
    print(Shape(1, "a") == Shape(1, "b"), Shape(1, "a") == Shape(2, "a"))
    print(same(Shape(1, "a"), Shape(1, "b")), same(Shape(1, "a"), Square(1, "b")), same(Square(1, "a"), Shape(1, "b")))
    print(same(Square(1, "a"), Square(1, "b")), same(Square(1, "a"), Square(1, "a")), Square(1, "a") == Square(1, "b"))


if __name__ == "__main__":
    main()
