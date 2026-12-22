import itertools
from collections import Counter, deque


def total(xs: list[int]) -> int:
    out = 0
    for x in xs:
        out += x
    return out


def key(word: str) -> int:
    return len(word)


def items() -> list[str]:
    return ["a", "b", "a"]


def main() -> None:
    counted = Counter(items())
    print(counted["a"], counted.most_common(1))
    queue = deque([1, 2, 3])
    queue.append(total([4, 5]))
    print(list(queue), key("abc"))
    for name, group in itertools.groupby(["x", "yy", "zz"], key):
        print(name, len(list(group)))


if __name__ == "__main__":
    main()
