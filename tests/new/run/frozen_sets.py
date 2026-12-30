KEEP = frozenset({"a", "b"})

def has(x: str, among: frozenset[str] = KEEP) -> bool:
    return x in among

def size(xs: set[int]) -> int:
    return len(xs)

def main() -> None:
    a = frozenset([3, 1, 2])
    b: frozenset[int] = frozenset()
    print(a, b, len(a), sorted(a), 1 in a, has("a"), has("z"))
    print(a | {9}, a & {1, 2}, a - {1}, {1, 7} | a, a == frozenset({1, 2, 3}), a <= {1, 2, 3, 4})
    print(size({1}), a.union([5]), a.isdisjoint({8}))
    d = {frozenset({1, 2}): "x", b: "e"}
    print(d[frozenset({2, 1})], d[b], hash(frozenset({1, 2, 3})), hash(b))
    c = a
    print(c, set(a), {x * 2 for x in a}, frozenset(x for x in range(3)))
    s = {frozenset({1}), frozenset({1})}
    print(len(s), {1, 2, 3} == a, a != {1}, bool(b))
    for x in a:
        print(x)

if __name__ == "__main__":
    main()
