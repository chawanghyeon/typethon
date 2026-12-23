from dataclasses import dataclass
from decimal import Decimal


@dataclass
class Row:
    tags: tuple[int, ...]
    words: list[str]


@dataclass
class Line:
    price: Decimal


@dataclass
class Role:
    perms: frozenset[str]


def tuples() -> None:
    rows = [Row((1, 2, 3), []), Row((4, 5), [])]
    old = rows[0].tags
    rows[0].tags += (9, 9, 9, 9)
    fresh = [Row((7, 7, 7), []) for _ in range(4)]
    print(old, rows, len(fresh))
    rows[1].tags += (kept := rows[1].tags)
    print(kept, rows[1])


def texts() -> None:
    rows = [Row((), ["a" + str(1), "b" + str(2)])]
    first = rows[0].words[0]
    rows[0].words[0] += "!" * 40
    print(first, rows)
    second = rows[0].words[1]
    rows[0].words += ["c" + str(i) for i in range(20)]
    print(second, len(rows[0].words))


def decimals() -> None:
    lines = [Line(Decimal("123456789012345678901234567.25")), Line(Decimal("2.50"))]
    before = lines[0].price
    lines[0].price += Decimal("1000000000000000000000000.50")
    lines[1].price *= Decimal(3)
    print(before, lines[0].price, lines[1].price)


def frozensets() -> None:
    roles = {"admin": Role(frozenset({"read" + str(1)})), "guest": Role(frozenset())}
    before = roles["admin"].perms
    roles["admin"].perms |= frozenset({"write" + str(2)})
    fresh = [frozenset({"none" + str(i)}) for i in range(4)]
    print(sorted(before), sorted(roles["admin"].perms), len(fresh))


def loops() -> None:
    names = ["alpha" + str(1), "beta" + str(2)]
    for name in names:
        names[0] *= 2
        fresh = ["omega" + str(i) for i in range(4)]
        print(name, len(fresh))
    print(names)
    for part in names:
        names[1] += part
    print(names)
    numbers = [1, 2, 3]
    for number in numbers:
        numbers[1] += 10
        print(number)
    print(numbers)
    for i, name in enumerate(names):
        names[0] += "!"
        print(i, name)


def main() -> None:
    tuples()
    texts()
    decimals()
    frozensets()
    loops()


if __name__ == "__main__":
    main()
