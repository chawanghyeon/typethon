from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class P:
    name: str
    age: int


def numbers(n: int) -> Iterator[int]:
    yield from range(n)


def widest(rows: list[str]) -> int:
    return max((len(row) for row in rows), default=0)


def first(xs: list[int]) -> int | None:
    return min(xs, default=None)


def main() -> None:
    people = [P("a", 3), P("b", 5), P("c", 1)]
    for limit in (2, 9):
        best = max((p.name for p in people if p.age > limit), key=len, default=None)
        print(best, max([p.age for p in people if p.age > limit], default=None))
        oldest = max([p for p in people if p.age > limit], key=lambda p: p.age, default=None)
        print("nobody" if oldest is None else oldest.name)
    print(max((x for x in [3, 4]), key=lambda x: -x), sorted((x for x in [3, 4]), key=lambda x: -x))
    print(first([]), first([4, 2]), widest([]), widest(["a", "bcd"]))
    d = {"a": 3, "b": 7}
    e: dict[str, int] = {}
    print(max(d.values(), default=None), max(e.values(), default=None), max(d, default=None), min(e, default=None))
    print(max(d.items(), key=lambda kv: kv[1], default=None), max(e.items(), key=lambda kv: kv[1], default=None))
    print(max(d, key=lambda k: d[k], default=None), max(e, key=lambda k: e[k], default="none"))
    print(max(numbers(4), default=None), max(map(len, ["a", "bb"]), default=None))
    print(max((n for n in numbers(0)), default=None))


if __name__ == "__main__":
    main()
