from collections import Counter, defaultdict
from dataclasses import dataclass


@dataclass
class V:
    n: int

    def __add__(self, other: "V") -> "V":
        return V(self.n + other.n)


@dataclass
class Holder:
    v: V


COUNTS: Counter[str] = Counter()
GROUPS: defaultdict[int, list[str]] = defaultdict(list)
HOLDERS = [Holder(V(1)), Holder(V(2))]
VALUES = {"a": V(1)}
calls = 0
current = "a"


def index(i: int) -> int:
    global calls
    calls += 1
    print("index", i, calls)
    return i


def moved(n: int) -> int:
    global current
    current += "b"
    return n


def main() -> None:
    global COUNTS
    global GROUPS
    global HOLDERS
    global VALUES
    COUNTS["ab"[index(1)]] += index(3)
    COUNTS["b"] += COUNTS["b"]
    GROUPS[index(2)] += ["x"]
    HOLDERS[index(0)].v += V(index(4))
    VALUES["ab"[index(0)]] += V(5)
    print(COUNTS["b"], GROUPS[2], HOLDERS, VALUES, calls)
    steps = [1, 2]
    steps[index(1)] += moved(3)
    print(steps, current)


if __name__ == "__main__":
    main()
