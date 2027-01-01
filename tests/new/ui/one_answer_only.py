from typethon import inout


class Node:
    def __init__(self, label: str) -> None:
        self.label: str = label


class Holder:
    def __init__(self, first: Node | None) -> None:
        self.first: Node | None = first


class Shape:
    def area(self) -> int:
        return 1


class Big(Shape):
    def area(self) -> int:
        return 9


class Tally:
    def __init__(self) -> None:
        self.n: int = 0

    def __iadd__(self: inout["Tally"], k: int):
        self.n += k
        return self


def emptied(h: inout[Holder]) -> None:
    h.first = None
    print(h.first.label)


def paired(strict: bool) -> None:
    for a, b in zip([1], [2], strict=strict):
        print(a, b)


def plain(s: Shape) -> int:
    return Shape.area(s)


def lengths(line: str) -> int:
    line = line.split(" ")
    line = [len(p) for p in line]
    return sum(line)


def alike(a: int, b: int) -> bool:
    return type(a) == type(b)


def note(seen, name: str) -> None:
    seen.add(name)


def double(x):
    return x + x


def main() -> None:
    emptied(Holder(Node("a")))
    paired(True)
    print(plain(Big()), lengths("a bc"), alike(1, 2))
    t = Tally()
    t += 1
    seen = set()
    note(seen, "a")
    print(seen, double(1), double("a"))


if __name__ == "__main__":
    main()
