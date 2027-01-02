from collections import Counter


def main() -> None:
    c = Counter("abracadabra")
    print(c, c["a"], c["z"], c.most_common(2), c.total(), len(c))
    c["a"] += 2
    c["q"] += 1
    c.update("aab")
    c.update({"b": 5})
    c.subtract("zz")
    print(c, sorted(c.elements()))
    d = Counter({"a": 3, "b": 1})
    e = Counter(a=1, c=4)
    print(d + e, d - e, d | e, d & e, +d, -e, d == e, d <= e)
    d += e
    print(d, "a" in d, d.get("x"), d.pop("a"), dict(d))
    del d["nothing"]
    for k, v in c.items():
        print(k, v)
    s: Counter[str] = Counter()
    for w in "x y x".split():
        s[w] += 1
    print(s, max(s, key=s.get), sorted(s.items(), key=lambda p: -p[1]))


if __name__ == "__main__":
    main()
