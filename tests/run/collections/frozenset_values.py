from dataclasses import dataclass

KEYWORDS = frozenset({"if", "else", "while"})
PRIMES = frozenset((2, 3, 5, 7, 11))
SMALL = frozenset([1, 2, 3, 4])
NONE: frozenset[str] = frozenset()


@dataclass
class Group:
    name: str
    members: frozenset[int]


def make(n: int) -> frozenset[int]:
    s: set[int] = set()
    for i in range(n):
        s.add(i * 7 % 11)
    return frozenset(s)


def describe(word: str) -> str:
    if word in KEYWORDS:
        return word + ": keyword"
    return word + ": name"


def keep(a: frozenset[int], b: frozenset[int]) -> list[frozenset[int]]:
    return [a, b, a, a | b]


def main() -> None:
    print(describe("if"), describe("x"), len(KEYWORDS), len(NONE), NONE)
    print(2 in PRIMES, 4 in PRIMES, PRIMES, SMALL, PRIMES & SMALL, PRIMES - SMALL)
    seen: set[frozenset[int]] = set()
    for n in range(8):
        seen.add(make(n))
        seen.add(make(n))
    print(len(seen), seen)
    by_set: dict[frozenset[int], str] = {}
    for n in range(6):
        by_set[make(n)] = "n" + str(n)
    print(by_set, by_set[make(3)], make(4) in by_set, frozenset({100}) in by_set)
    del by_set[make(2)]
    print(len(by_set), by_set.get(make(5)), by_set.get(make(2)))
    g = Group("g", make(5))
    h = Group("h", g.members)
    print(g, h, g == h, g.members == h.members)
    both = keep(make(3), make(4))
    print(both, len(both), both[0] == both[2], both[3] in both)
    first = both[0]
    second = first
    print(first | frozenset({50}), second, first)
    pair = (make(2), make(3))
    print(pair, pair[0] | pair[1])
    opt: frozenset[int] | None = None
    print(opt)
    opt = make(3)
    if opt is not None:
        print(opt, len(opt))
    nested: set[frozenset[frozenset[int]]] = set()
    nested.add(frozenset({make(1), make(2)}))
    nested.add(frozenset({make(2), make(1)}))
    print(nested, len(nested))
    words = frozenset(["a", "b"])
    print(words == frozenset(("b", "a")), frozenset({(1, 2), (3, 4)}), frozenset({1}) == frozenset({1}))
    x = make(4)
    x |= frozenset({70, 80})
    x -= frozenset({0})
    y = x
    x &= frozenset({1, 2, 3, 70})
    print(x, y)
    raw = {1, 2, 3}
    raw |= x
    print(sorted(raw))
    try:
        print(by_set[frozenset({999})])
    except KeyError as err:
        print("missing", err)


if __name__ == "__main__":
    main()
