def build(seed: int, size: int, spread: int) -> frozenset[int]:
    s: set[int] = set()
    r = seed
    for _ in range(size):
        r = (r * 1103515245 + 12345) % 2147483648
        v = r % spread - spread // 3
        if r % 5 == 0:
            s.discard(v)
        else:
            s.add(v * 37 if r % 7 == 0 else v)
    return frozenset(s)


def numbers(seed: int, size: int) -> list[int]:
    out: list[int] = []
    r = seed
    for _ in range(size):
        r = (r * 69069 + 1) % 4294967296
        out.append(r % 90 - 30)
    return out


def show(a: frozenset[int], b: frozenset[int]) -> None:
    print(a | b, a & b, a - b, b - a, a ^ b, b ^ a)
    print(a < b, a <= b, a > b, a >= b, a == b, a != b, a.isdisjoint(b), b.issubset(a), a.issuperset(b))


def mixed(a: frozenset[int], b: set[int]) -> None:
    print(a | b, a & b, a - b, a ^ b)
    print(b | a, b & a, b - a, b ^ a)
    print(a == b, b == a, a != b, a <= b, b <= a, a < b, b > a)
    print(a.union(b), a.intersection(b), a.difference(b), a.symmetric_difference(b))
    print(b.union(a), b.intersection(a), b.difference(a), b.symmetric_difference(a))
    print(a.issubset(b), a.issuperset(b), a.isdisjoint(b), b.isdisjoint(a))


def main() -> None:
    for seed in range(5):
        a = build(seed, 40 + seed * 17, 60)
        b = build(seed + 100, 12 + seed * 5, 50)
        show(a, b)
        show(b, a)
        show(a, a)
        items = numbers(seed, 15 + seed * 3)
        print(a.union(items), a.intersection(items), a.difference(items), a.symmetric_difference(items))
        print(a.issubset(items), a.issuperset(items), a.isdisjoint(items))
        print(a.union(b, items, a), a.intersection(b, items), a.difference(b, items))
        mixed(a, set(b))
        c = a.copy()
        print(c == a, len(c), len(a), 5 in a, 5 not in a, bool(a))
        total = 0
        for x in a:
            total += x
        print(total, sorted(a), min(a), max(a), sum(a))
        print(frozenset(items), frozenset(a), frozenset(set(items)), frozenset(x * 2 for x in items))
    e: frozenset[int] = frozenset()
    print(e, len(e), e == frozenset(), e | e, e <= e, e < e, repr(e), str(e))
    print(sorted(frozenset("hello")), frozenset([1, 2, 2, 3]), frozenset((4, 5, 4)), frozenset({1, 2, 3}))
    print(frozenset({"a", "b"}) == frozenset(["b", "a"]), len(frozenset("abca")))


if __name__ == "__main__":
    main()
