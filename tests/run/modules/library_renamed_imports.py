import collections as col
import itertools as it
from collections import Counter as Count
from collections import defaultdict as table
from functools import reduce as fold
from pathlib import Path as FilePath


def added(a: int, b: int) -> int:
    return a + b


def folder() -> FilePath:
    return FilePath("a") / "b.txt"


def main() -> None:
    chain = "mine"
    print(list(it.chain([1], [2])), chain, fold(added, [1, 2, 3]))
    groups: table[str, list[int]] = table(list)
    groups["x"].append(1)
    seen: col.deque[int] = col.deque([1, 2], maxlen=2)
    seen.append(3)
    print(groups["x"], list(seen), Count("abca").most_common(1), folder().suffix)


if __name__ == "__main__":
    main()
