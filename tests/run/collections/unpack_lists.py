import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def pairs(lines: list[str]) -> dict[str, int]:
    return {name: int(count) for name, count in [line.split("=") for line in lines]}


def swapped(items: list[int]) -> list[int]:
    held = items.copy()
    held[1], held[0] = held
    return held


def ends(points: tuple[int, ...]) -> int:
    first, last = points
    return first - last


def reason(text: str) -> str:
    try:
        name, value = text.split(":")
    except ValueError as e:
        return str(e).partition(" (")[0]
    return f"{name}/{value}"


def halves(n: int) -> Iterator[list[list[int]]]:
    for i in range(n):
        yield [[i], [i, i + 1]]


def places() -> None:
    d = {"k": "v=w"}
    d["l"], d["r"] = d["k"].split("=")
    print(d)
    (a, b), c = "1:2".split(":"), 3
    print(a, b, c)
    for (p, q), n in zip([["a", "b"], ["c", "d"]], [1, 2], strict=True):
        print(p, q, n)


def iterators() -> None:
    for name, count in csv.reader(io.StringIO("a,1\nb,2\n")):
        print(name, int(count))
    for left, right in halves(3):
        left.append(9)
        print(left, right)
    print(dict(p.split("=") for p in ["a=1", "b=2"]))  # type: ignore
    print([f"{p}{q}" for p, q in map(lambda s: s.split("-"), ["a-b", "c-d"])])
    try:
        print(dict(p.split("=") for p in ["a=1", "b"]))  # type: ignore
    except ValueError:
        print("not a pair")


def main() -> None:
    key, value = "color=red".split("=")
    print(key, value)
    for name, count in pairs(["ab=1", "cd=22"]).items():
        print(name, count)
    rows = [["a", "1"], ["b", "2"]]
    for left, right in rows:
        print(left + right)
    for i, (left, right) in enumerate(rows):
        print(i, left, right)
    print([left for i, (left, _) in enumerate(rows)])
    row = ["x", "y", "z"]
    a, b, c = row
    print(a, b, c, len(row))
    print(swapped([1, 2]), ends((7, 3)))
    print(reason("a:b"), reason("a"), reason("a:b:c"))
    grid = [[1], [2, 3]]
    top, bottom = grid
    bottom.append(4)
    print(top, bottom)
    start, stop = [Point(1, 2), Point(3, 4)]
    start.x += 5
    print(start, stop)
    try:
        print([left for i, (left, _) in enumerate([["a", "b", "c"]])])
    except ValueError:
        print("three")
    try:
        for left, right in [["only"]]:
            print(left, right)
    except ValueError as e:
        print(e)
    places()
    iterators()


if __name__ == "__main__":
    main()
