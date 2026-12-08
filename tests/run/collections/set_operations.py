def build(seed: int, size: int, spread: int) -> set[int]:
    s: set[int] = set()
    r = seed
    for _ in range(size):
        r = (r * 1103515245 + 12345) % 2147483648
        v = r % spread - spread // 3
        if r % 5 == 0:
            s.discard(v)
        else:
            s.add(v * 37 if r % 7 == 0 else v)
    return s


def numbers(seed: int, size: int) -> list[int]:
    out: list[int] = []
    r = seed
    for _ in range(size):
        r = (r * 69069 + 1) % 4294967296
        out.append(r % 90 - 30)
    return out


def farthest(s: set[int]) -> int:
    return max(s, key=lambda v: (v * v, v))


def extremes(seed: int, a: set[int], b: set[int], g: set[int]) -> None:
    print(min(a, key=lambda v: (v % 7, -v)), max(b, key=lambda v: v % 11), farthest(a), min(g, key=abs))
    print(min(build(seed, 30, 40), key=lambda v: v % 9), max(a | b, key=lambda v: -v))


def show(a: set[int], b: set[int]) -> None:
    print(a | b, a & b, a - b, b - a, a ^ b, b ^ a)
    print(a < b, a <= b, a > b, a >= b, a == b, a != b, a.isdisjoint(b), b.issubset(a), a.issuperset(b))


def main() -> None:
    for seed in range(6):
        a = build(seed, 40 + seed * 17, 60)
        b = build(seed + 100, 12 + seed * 5, 50)
        show(a, b)
        show(b, a)
        show(a, a)
        items = numbers(seed, 15 + seed * 3)
        print(a.union(items), a.intersection(items), a.difference(items), a.symmetric_difference(items))
        print(a.issubset(items), a.issuperset(items), a.isdisjoint(items))
        print(a.union(b, items, a), a.intersection(b, items), a.difference(b, items), a.union(a, b), b.union(a, a))
        h = a.copy()
        h.update(b, items, b)
        k = a.copy()
        k.intersection_update(items, b)
        m = a.copy()
        m.difference_update(b, items)
        print(h, k, m)
        c = a.copy()
        c |= b
        d = a.copy()
        d &= b
        e = a.copy()
        e -= b
        f = a.copy()
        f ^= b
        print(c, d, e, f)
        c.update(items)
        d.intersection_update(items)
        e.difference_update(items)
        f.symmetric_difference_update(items)
        print(c, d, e, f, len(c), len(d), len(e), len(f))
        g = a.copy()
        g.difference_update(b)
        g.add(1000)
        g.add(-1000)
        print(g)
        first = g.pop()
        second = g.pop()
        print(first, second, g)
        extremes(seed, a, b, g)
    small = {-1, 3}
    big = build(9, 300, 400)
    print(big - small, len(big - small), small - big, {-2, -1} | {1 << 61, -(1 << 61)})
    print({1, 2} < {1, 2, 3}, {1, 2, 3} > {1, 2}, {1, 2} <= {1, 2}, {3} >= {1}, set() < {1})
    words = {"a", "b", "c"}
    print(len(words | {"d"}), "b" in words & {"b", "z"}, "c" in words - {"a"}, words >= {"a"})
    words ^= {"a", "q"}
    words -= {"b"}
    print(len(words), "q" in words, "a" in words)
    sized = {"tree", "a", "seven", "bb"}
    print(min(sized, key=len), max(sized, key=len), min(sized, key=lambda w: w[-1]))


if __name__ == "__main__":
    main()
