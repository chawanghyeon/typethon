from typing import Self

from typethon import inout


class Part:
    def __init__(self, price: int) -> None:
        self.price: int = price


class Book:
    def __init__(self) -> None:
        self.rows: dict[str, tuple[int, list[tuple[int, str]]]] = {"a": (1, [(2, "b")]), "b": (3, [])}
        self.names: list[str] = ["a", "b"]
        self.parts: dict[str, Part] = {"p": Part(4)}
        self.tags: set[int] = {1, 2}
        self.seen: dict[str, int] = {}

    def cost(self: inout[Self], name: str) -> int:
        base, parts = self.rows[name]
        total = base
        for amount, part in parts:
            total += amount * self.cost(part)
        self.seen[name] = total
        return total

    def raised(self: inout[Self], name: str) -> int:
        self.parts[name].price += 1
        return self.parts[name].price

    def every(self: inout[Self]) -> int:
        return sum([self.cost(name) for name in self.names])

    def numbered(self: inout[Self]) -> None:
        for i, name in enumerate(self.names):
            self.seen[name * i] = self.cost(name)

    def note(self: inout[Self], name: str, n: int) -> None:
        self.seen[name] = n + 1

    def keyed(self: inout[Self]) -> None:
        for name in self.parts:
            print(self.raised(name))

    def tagged(self: inout[Self]) -> None:
        for tag in self.tags:
            self.note("tag", tag)


def main() -> None:
    b = Book()
    print(b.every())
    b.numbered()
    b.keyed()
    b.tagged()
    print(b.seen)


if __name__ == "__main__":
    main()
