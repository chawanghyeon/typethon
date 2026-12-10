# ruff: noqa: RUF005
from dataclasses import dataclass


@dataclass
class Path:
    name: str
    steps: tuple[int, ...]


def total(xs: tuple[int, ...]) -> int:
    s = 0
    for x in xs:
        s += x
    return s


def spread(n: int) -> tuple[int, ...]:
    return tuple(i * i for i in range(n))


def words() -> tuple[str, ...]:
    return ("a", "bb", "ccc")


def main() -> None:
    t: tuple[int, ...] = (3, 1, 2)
    empty: tuple[int, ...] = ()
    one: tuple[int, ...] = (7,)
    print(t, empty, one, len(t), len(empty))
    print(t[0], t[-1], t[1:], t[::-1], sorted(t))
    print(2 in t, 9 in t, t.count(1), t.index(2))
    print(t == (3, 1, 2), t != one, t < (3, 2), empty < one)
    print(total(t), total(()), total((5, 5)), sum(t), min(t), max(t))
    print(spread(4), words(), f"{t}", str(one), repr(empty))
    joined = t + one + (8, 9)
    print(joined, one * 3, len(joined))
    seen: dict[tuple[int, ...], str] = {t: "first", (): "none"}
    seen[one] = "one"
    print(seen[(3, 1, 2)], seen[()], len(seen), (7,) in seen)
    keys: set[tuple[int, ...]] = {(1, 2), (1,), ()}
    print(keys)
    p = Path("p", (1, 2))
    p.steps = p.steps + (3,)
    print(p, p.steps[2])
    xs = [4, 5, 6]
    frozen = tuple(xs)
    xs.append(7)
    print(frozen, xs, tuple("ab"), tuple(x * 2 for x in xs))
    for i, v in enumerate(words()):
        print(i, v)
    acc: tuple[str, ...] = ()
    for w in words():
        acc = acc + (w.upper(),)
    print(acc, list(acc))
    grid: list[tuple[int, ...]] = [(1,), (2, 3)]
    grid.append(t)
    print(grid, [len(g) for g in grid])


if __name__ == "__main__":
    main()
