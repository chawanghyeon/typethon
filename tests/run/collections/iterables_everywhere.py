from collections.abc import Iterator
from typing import NamedTuple


class Color(NamedTuple):
    red: int
    green: int
    blue: int


def digits(n: int) -> Iterator[str]:
    while n:
        yield str(n % 10)
        n //= 10


def total(point: tuple[float, float, float]) -> float:
    return sum(point, 0.0)


def rgb(name: str) -> tuple[int, int, int]:
    print("rgb", name)
    return (len(name), 2, 3)


def shout(word: str) -> str:
    return word.upper()


def noted(word: str) -> str:
    print("noted", word)
    return word


def sets() -> None:
    letters = {"a", "b", "c"}
    fixed = frozenset("abcdef")
    word = "cab"
    pair = ("a", "z")
    print(letters.isdisjoint("xyz"), letters.issuperset(word), fixed.issuperset(word[0:2]), letters.issubset(fixed))
    print(sorted(letters.union("de", pair)), sorted(letters.intersection(pair)), sorted(letters.difference("a")))
    print(sorted(letters.union({"k": 1})), sorted(letters.symmetric_difference(("a", "q"))))
    letters.update("xy")
    letters.update(c * 2 for c in "pq")
    letters.difference_update(("x", "y"))
    print(sorted(letters))
    table = {1: "a", 2: "b"}
    numbers = {1, 5}
    print(sorted(numbers.union(range(3))), numbers.isdisjoint(table), sorted(numbers.union(table.keys())))
    numbers.update(range(7, 9), [4])
    print(sorted(numbers), numbers.issuperset(x for x in (1, 4)), sorted(numbers.union(b"\x02")))
    seen = {"1", "2"}
    print(seen.issubset(digits(1234)), sorted(seen.union(table.values())), sorted(seen.union(map(str, table))))
    print(sorted(seen.union("a", map(shout, ["b"]), digits(50))), seen.isdisjoint(map(noted, ["3", "2", "4"])))
    if not seen.issuperset(noted(word) for word in ("1", "2", "5")):
        print("one is missing")


def fixed_tuples() -> None:
    point = (3.5, 1.5, 2.0)
    print(max(point), min(point), total(point), 2 in (3, 2), "q" in ("p", "z"))
    for value in point:
        print(value, end=" ")
    print()
    print([a + b for a, b in zip(point, (1.0, 2.0, 3.0), strict=False)], sorted(point), list(enumerate(rgb("ab"))))
    print([x * 2 for x in rgb("abc")], ",".join(("p", "q")), max(point, key=lambda v: -v))
    red, *rest = rgb("abcd")
    print(red, rest, sum(Color(1, 2, 3)), [c for c in Color(7, 8, 9)])


def nested() -> None:
    names, sizes = ["ann", "bob"], [3, 4, 5]
    for i, (name, size) in enumerate(zip(names, sizes, strict=False)):
        print(i, name, size)
    for k, (left, right) in enumerate(zip("abc", "abd", strict=False), 1):
        if left != right:
            print("differ at", k)
            break
    for pair in zip(names, sizes, strict=False):
        print(pair, pair[0])
    for i, pair in enumerate(zip(names, sizes, strict=False)):
        print(i, pair)
    for (a, b), c in zip(zip(names, sizes, strict=False), "xyz", strict=False):
        print(a, b, c)
    print([i * size for i, (_, size) in enumerate(zip(names, sizes, strict=False))])
    print(list(enumerate(zip(names, sizes, strict=False))), dict(enumerate(zip(names, sizes, strict=False))))
    print(
        sorted(zip(sizes, names, strict=False)),
        dict(zip(names, sizes, strict=False)),
        any(n == s for n, s in zip(sizes, [0, 4], strict=False)),
    )
    print(
        max(i * s for i, s in enumerate(sizes)), all(i < s for i, (_, s) in enumerate(zip(names, sizes, strict=False)))
    )
    try:
        for i, (name, size) in enumerate(zip(names, sizes, strict=True)):
            print(i, name, size)
    except ValueError as err:
        print(err)


def mapped() -> None:
    words = ["a", "b", "a"]
    print(dict.fromkeys(map(shout, words), 0), sorted(set(map(shout, words))), list(dict.fromkeys(map(shout, words))))
    out = ["z"]
    out.extend(map(shout, words))
    print(out)


def main() -> None:
    n = 65
    print(bytes((n,)), bytes((n, 66)), bytes(range(3)), bytes(x + 1 for x in (1, 2)))
    code = (72, 105)
    print(bytes(code), bytes([1, 2]), bytes(2))
    sets()
    fixed_tuples()
    nested()
    mapped()


if __name__ == "__main__":
    main()
