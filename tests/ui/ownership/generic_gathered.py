from typing import TypeVar

K = TypeVar("K")
V = TypeVar("V")


def values(d: dict[K, V]) -> list[V]:
    return list(d.values())


def keys(d: dict[K, V]) -> set[K]:
    return set(d.keys())


def both(xs: list[V], ys: list[V]) -> list[V]:
    return xs + ys


def cut(xs: list[V]) -> list[V]:
    return xs[1:]


def merged(a: dict[K, V], b: dict[K, V]) -> dict[K, V]:
    return {**a, **b}


def flipped(d: dict[K, V]) -> dict[V, K]:
    return {v: k for k, v in d.items()}


def main() -> None:
    d = {"a": 1}
    print(values(d), keys(d), both([1], [2]), cut([1, 2]), merged(d, d), flipped(d))


if __name__ == "__main__":
    main()
