from typing import TypeVar

K = TypeVar("K")


def table(keys: list[int]) -> dict[int, int]:
    return {k: k * 2 for k in keys}


def shared(a: dict[K, int], b: dict[K, int]) -> set[K]:
    return a.keys() & b.keys()


def show(first: list[int], second: list[int]) -> None:
    a, b = table(first), table(second)
    s, fixed = set(second), frozenset(second)
    print("or", a.keys() | b.keys(), b.keys() | a.keys(), {first[0], 9} | a.keys(), fixed | a.keys())
    print("and", a.keys() & b.keys(), b.keys() & a.keys(), s & a.keys(), fixed & a.keys(), shared(a, b))
    print("sub", a.keys() - b.keys(), b.keys() - a.keys(), s - a.keys(), a.keys() - {first[0]})
    print("xor", a.keys() ^ b.keys(), b.keys() ^ a.keys(), s ^ a.keys(), a.keys() ^ frozenset(second))
    print("set", a.keys() | {5, 21}, a.keys() & set(second), a.keys() & {k * 4 for k in range(40)})
    print("all", a.keys() | b.keys() | table([5, 40]).keys())
    for k in a.keys() - b.keys():
        print(k, end=" ")
    print()


def main() -> None:
    show([16, 1, 2], [3, 4])
    show([16, 1, 2, 3, 4], [40, 3])
    show([8, 0, 24, 1], [1, 24, 8, 0, 7])
    show([n * 8 for n in range(9, 0, -1)], [n * 12 for n in range(8)])
    a = table([7, 32, 8, 0])
    del a[7]
    print(a.keys() | {1: 0}.keys(), {32: 0, 0: 1}.keys() & a.keys(), a.keys() ^ a.keys())
    print(dict.fromkeys([40, 1, 40]).keys() | a.keys(), a.keys() - dict.fromkeys([32]).keys())


if __name__ == "__main__":
    main()
