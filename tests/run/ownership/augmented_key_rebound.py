from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class V:
    n: int

    def __add__(self, other: "V") -> "V":
        return V(self.n + other.n)


def run(f: Callable[[], V]) -> V:
    return f()


def by_operator() -> None:
    word = "a"
    table = {"a": V(1), "b": V(100)}

    def shift() -> V:
        nonlocal word
        word = "b"
        return V(10)

    table[word] += shift()
    print(table, word)
    word = "a"
    table[word] += run(shift)
    print(table, word)


def by_counter() -> None:
    word = "a"
    counts = Counter({"a": 1, "b": 100})

    def shift() -> int:
        nonlocal word
        word = "b"
        return 10

    counts[word] += shift()
    print(counts["a"], counts["b"], word)


def main() -> None:
    by_operator()
    by_counter()


if __name__ == "__main__":
    main()
