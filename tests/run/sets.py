def churn(seed: int, rounds: int) -> set[int]:
    pool: set[int] = set()
    r = seed
    for i in range(rounds):
        r = (r * 1103515245 + 12345) % 2147483648
        v = r % 64 - 20
        if r % 3 == 0:
            pool.discard(v)
        else:
            pool.add(v)
        if i % 60 == 0:
            print(pool)
    return pool


def main() -> None:
    seen = {10, 1, 3}
    s: set[int] = set()
    for x in [5, 13, 21, 5]:
        s.add(x)
    print(seen, s, 13 in s, 4 not in s, len(s), bool(s))
    big = {1, 2, 3, 4, 5, 6, 7, 8, 9, 100, -1, -2, 1 << 40, 17, 33}
    loose = {1, 2, 3, 4, 5, 6, 7, 8, 9, 100, -1, -2, 1 << 40, 17, len(s) + 30}
    print(big, loose, big.copy(), loose.copy())
    s.discard(13)
    s.discard(99)
    s.remove(5)
    print(s, s == {21}, s != {21}, [{1, 2}, {3}], {"k": {9, 8}})
    words = set()
    for w in "the cat the hat".split():
        words.add(w)
    print(len(words), "cat" in words, "dog" in words)
    t = {8, 16, 24, 1, 32}
    print(t.pop(), t.pop(), t)
    t.clear()
    print(t, len(t), bool(t))
    t.add(3)
    print(t, s)
    flags = {True, False}
    print(flags, {-1, -2, 1 << 62, -(1 << 62)})
    total = 0
    for v in big:
        total += v
    print(total)
    pool = churn(7, 400)
    while len(pool) > 5:
        pool.pop()
    print(pool, churn(99, 130))
    try:
        t.remove(99)
    except KeyError as e:
        print("missing", e)
    t.clear()
    try:
        t.pop()
    except KeyError as e:
        print("empty", e)
    words.remove("cat")
    print(len(words), "cat" in words, {"x"} == {"x"}, len({"a", "b"}))


if __name__ == "__main__":
    main()
