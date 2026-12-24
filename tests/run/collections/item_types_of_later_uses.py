from collections import defaultdict


def a(rows: list[tuple[str, int]]) -> None:
    groups = {}
    for k, v in rows:
        if k not in groups:
            groups[k] = []
        groups[k].append(v)
    print(groups)


def b(rows: list[tuple[str, int]]) -> None:
    groups = defaultdict(list)
    for k, v in rows:
        groups[k].append(v)
    print(dict(groups))


def c(rows: list[tuple[str, int]]) -> None:
    groups = {}
    for k, v in rows:
        groups.setdefault(k, set()).add(v)
    print(sorted(groups["a"]))


def d(rows: list[tuple[str, int]]) -> None:
    groups = {}
    for k, v in rows:
        groups.setdefault(k, {})[str(v)] = v
    print(groups)


def e(rows: list[tuple[str, int]]) -> None:
    counts = defaultdict(int)
    for k, v in rows:
        counts[k] += v
    print(dict(counts))


def f(rows: list[tuple[str, int]]) -> None:
    seen = defaultdict(set)
    for k, v in rows:
        seen[k].add(v)
    print(sorted(seen["a"]))


def g(rows: list[tuple[str, int]]) -> None:
    counts = {}
    for k, v in rows:
        counts[k] = counts.get(k, 0) + v
    print(counts)


def h(rows: list[tuple[str, int]]) -> None:
    stats = {}
    for k, v in rows:
        if k not in stats:
            stats[k] = {"n": 0, "sum": 0}
        stats[k]["n"] += 1
        stats[k]["sum"] += v
    print(stats)


def i(rows: list[tuple[str, int]]) -> None:
    groups = {}
    for k, v in rows:
        groups.setdefault(k, []).append(v)
    print(groups)


def main() -> None:
    rows = [("a", 1), ("b", 2), ("a", 3)]
    a(rows)
    b(rows)
    c(rows)
    d(rows)
    e(rows)
    f(rows)
    g(rows)
    h(rows)
    i(rows)


if __name__ == "__main__":
    main()
