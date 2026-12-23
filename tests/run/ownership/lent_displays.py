from dataclasses import dataclass


@dataclass
class Item:
    name: list[str]


@dataclass
class User:
    name: str
    tags: list[str]


def make() -> list[User]:
    return [User("a", []), User("b", [])]


def fields() -> None:
    items = [Item(["a"])]
    names = [i.name for i in items]
    print(names, items)
    groups = {"a": [1], "b": [2]}
    copied = dict(groups.items())
    print(copied, groups)


def captured(items: list[int]) -> None:
    match items:
        case held:
            print([held])
    print(items)


def looped() -> None:
    xs = [1]
    n = 0
    while n < 3:
        n += 1
        for i in range(n):
            xs = [i]
        ys = xs
        print([ys.copy()])
    for x in [[1], [2]]:
        row = [x]
        print(row)


def sliced() -> None:
    rows = make()
    top = rows[:1]
    moved = rows
    print(top, moved)


def main() -> None:
    fields()
    captured([4])
    looped()
    sliced()


if __name__ == "__main__":
    main()
