from functools import partial, reduce


def add(a: int, b: int) -> int:
    return a + b


def join(sep: str, a: str, b: str) -> str:
    return a + sep + b


def scale_all(factor: int, xs: list[int]) -> list[int]:
    return [x * factor for x in xs]


def total(words: int, acc: int, word: str) -> int:
    return acc + words * len(word)


def spell(acc: str, n: int) -> str:
    return acc + str(n)


def main() -> None:
    n = 10
    sep = "-"
    xs = [1, 2, 3]
    print(sorted([3, 1, 2], key=partial(add, n)))
    print(list(map(partial(add, n), xs)))
    print(reduce(partial(join, sep), ["a", "b", "c"]))
    print(list(map(partial(scale_all, n), [xs.copy(), xs.copy()])))
    print(reduce(partial(total, 2), ["ab", "cde"], 0))
    print(reduce(spell, [1, 2, 3], ""))
    print(reduce(add, xs, 100), reduce(spell, xs, "n="))
    print(reduce(lambda acc, x: [*acc, x * 2], xs, [0]))
    print(reduce(lambda acc, w: acc + len(w), ["a", "bb"], 0.5))  # type: ignore


if __name__ == "__main__":
    main()
