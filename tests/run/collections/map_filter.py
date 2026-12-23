class Item:
    def __init__(self, name: str, size: int) -> None:
        self.name: str = name
        self.size: int = size


def double(v: int) -> int:
    return v * 2


def positive(v: int) -> bool:
    return v > 0


def names(items: list[Item]) -> None:
    print(list(map(lambda i: i.name, items)))
    print(", ".join(map(lambda i: i.name.upper(), items)))
    print(sum(map(lambda i: i.size, items)))
    big = [i.name for i in filter(lambda i: i.size > 1, items)]
    print(big)
    for name in map(lambda i: i.name + "!", items):
        print(name)
    for item in filter(lambda i: i.size > 1, items):
        print(item.name, item.size)


def numbers(xs: list[int]) -> None:
    print(list(map(double, xs)))
    print(list(map(str, xs)))
    print(list(filter(positive, xs)))
    print(list(filter(lambda v: v % 2 == 0, xs)))
    print(sum(filter(positive, xs)))
    print(max(map(double, xs)))
    print(any(map(positive, xs)), all(map(positive, xs)))
    print(sorted(map(lambda v: -v, xs)))
    print(dict(map(lambda v: (v, str(v)), xs)))
    print({v for v in map(double, xs)})
    print([v + 1 for v in map(double, xs) if v > 2])
    print([v for v in filter(positive, xs) if v < 5])
    print(tuple(map(double, xs)))
    print(",".join(map(str, xs)))
    for v in map(double, xs):
        if v > 6:
            break
        print(v)
    else:
        print("no break")
    for v in filter(positive, xs):
        if v > 2:
            continue
        print(v)
    for a, b in map(lambda v: (v, v * 2), xs):
        print(a, b)
    letters = list(map(str, range(3)))
    print(letters)


def main() -> None:
    items = [Item("ann", 1), Item("bob", 2), Item("cy", 3)]
    names(items)
    numbers([3, -1, 4, 0, 5])


if __name__ == "__main__":
    main()
