from dataclasses import dataclass, field


@dataclass
class A:
    n: int
    parts: tuple[int, ...] = ()
    names: tuple[str, ...] = field(default_factory=lambda: tuple(str(n) for n in range(3)))


DAYS: tuple[str, ...] = ("mon", "tue", "wed")


def total(xs: tuple[int, ...]) -> int:
    return len(xs) + sum(xs)


def rows(words: list[str]) -> list[tuple[str, ...]]:
    return [tuple(word.split("-")) for word in words]


def main() -> None:
    a = A(1)
    b = A(2, (3, 4))
    print(a, b, b.parts[-1], a == b)
    print(total((1, 2)), total(()), total(b.parts))
    xs = tuple([3, 1, 2])
    ys = xs
    print(xs, ys, xs + ys, xs[1:], xs * 2, sorted(xs), max(xs), 3 in xs, len(xs))
    for x in xs:
        print(x, end=" ")
    print(DAYS[1], DAYS, rows(["a-b", "c"]))
    seen: dict[tuple[str, ...], int] = {}
    for row in rows(["a-b", "c", "a-b"]):
        seen[row] = seen.get(row, 0) + 1
    print(seen, xs == (3, 1, 2), xs < ys, hash(xs) == hash((3, 1, 2)))
    try:
        print(xs[5])
    except IndexError as err:
        print(err)
    one, two, three = xs
    print(one, two, three, DAYS.index("wed"), DAYS.count("x"))
    lists: tuple[list[int], ...] = ([1], [2, 3])
    print(lists, [len(x) for x in lists])


if __name__ == "__main__":
    main()
