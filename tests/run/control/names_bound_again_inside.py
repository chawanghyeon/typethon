from dataclasses import dataclass


@dataclass
class Circle:
    radius: int


@dataclass
class Square:
    side: int


def targets() -> None:
    rows = [((1, 2), [3, 1, 2]), ((4, 5), [6, 0])]
    print([[a for a in ys] for (a, b), ys in rows])
    print([sorted(ys, key=lambda a: -a) for (a, b), ys in rows])
    print([[a + b for a in range(a)] for (a, b), ys in rows])
    print({b: sum(b for b in ys) for (a, b), ys in rows})
    print([a for (a, b), ys in rows for a in ys if a > 1])


def mapped() -> None:
    xs = [3, 1, 2]
    print([v for v in map(lambda n: max(xs, key=lambda n: -n) + n, [1, 2])])
    print([v for v in map(lambda n: sum(n for n in range(n)), xs)])
    print([v for v in filter(lambda n: any(n == 2 for n in range(n)), xs)])
    for v in map(lambda n: max(xs, key=lambda n: -n) + n, [1, 2]):
        print(v)
    for v in filter(lambda n: len([n for n in xs if n > 1]) == n, xs):
        print(v)


def guarded(shape: Circle | Square, sizes: list[int]) -> str:
    match shape:
        case Circle(size) if [size for size in sizes] == [1, 2]:
            return f"all {size}"
        case Circle(size) if any(shape > size for shape in sizes):
            return f"circle under {max(sizes)}"
        case Square(size) if min(sizes, key=lambda size: -size) == size:
            return f"largest {size}"
        case _:
            return "other"


def main() -> None:
    targets()
    mapped()
    print(guarded(Circle(9), [1, 2]), guarded(Circle(4), [3, 5]), guarded(Circle(6), [3, 5]))
    print(guarded(Square(5), [3, 5, 4]), guarded(Square(3), [3, 5]))


if __name__ == "__main__":
    main()
