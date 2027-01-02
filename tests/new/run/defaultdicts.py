from collections import defaultdict


def start() -> int:
    return 10


def main() -> None:
    d: defaultdict[str, list[int]] = defaultdict(list)
    d["a"].append(1)
    d["b"].append(2)
    d["a"].append(3)
    print(d, d["z"], len(d), d.get("q"))
    for k, v in d.items():
        v.append(0)
        print(k, v)
    n: defaultdict[str, int] = defaultdict(int)
    for w in "a b a".split():
        n[w] += 1
    print(dict(n), sorted(n.items()), n)
    m = defaultdict(lambda: defaultdict(int))
    m["x"]["y"] += 5
    print(m["x"]["y"], len(m))
    s: defaultdict[int, int] = defaultdict(start)
    s[1] += 1
    print(s[1], s[2], 3 in s)
    g = defaultdict(set)
    g[1].add("k")
    print(g[1])


if __name__ == "__main__":
    main()
