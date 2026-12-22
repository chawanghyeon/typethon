from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Point:
    x: int


def points(n: int) -> list[Point]:
    return [Point(i) for i in range(n)]


def rows(n: int) -> list[list[int]]:
    return [[i, i * 2] for i in range(n)]


def counted(n: int) -> Iterator[str]:
    for i in range(n):
        yield "item" + str(i)


def table() -> dict[str, list[int]]:
    return {"a": [1], "b": [2, 3]}


def joined(a: list[str], b: list[str]) -> list[str]:
    return [*a, "-", *b]


def main() -> None:
    ints = [1, 2]
    names = ["ann", "bo" + "b"]
    seen = {3, 4}
    ages = {"ann": 30}
    more = {"bob": 25, "ann": 31}
    print([*ints, 9, *ints], [*ints], [*seen])
    print(["0", *names, "z", *names, *"hi"], joined(names, []), joined([], names))
    print([*range(3), *ints], {*ints, *seen, 7}, {*ints}, {*"hello"} == set("helo"))
    print({**ages, "cy": 1, **more}, {"z": 0, **ages}, {**more, **more})
    print([*counted(2), "end"], [*points(2), Point(9)], [*more])
    t: tuple[int, ...] = (*ints, 5)
    u: tuple[str, ...] = (*names, *names)
    print(t, u, len((*ints, *ints, 0)))
    made = [*rows(2), [7]]
    made[0].append(5)
    kept = {**table(), "c": [4], **{"a": [0]}}
    kept["b"].append(8)
    print(made, kept, [*[[1], [2]], [3]])
    objs = [*points(1), *points(2)]
    objs[0].x = 5
    print(objs)
    dup = [*names]
    dup[0] = "changed"
    print(dup, names)
    nothing: list[int] = []
    print(*ints)
    print(*names, sep=", ")
    print("n:", *ints, end="!\n")
    print(*nothing, sep="-")
    print(*[1.5, 2.0], *"ab", True, sep="|")


if __name__ == "__main__":
    main()
