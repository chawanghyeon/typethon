from collections import Counter, OrderedDict, defaultdict, deque


def scalars() -> None:
    counts: defaultdict[str, int] = defaultdict(int)
    for word in ["a", "b", "a", "c", "a"]:
        counts[word] += 1
    print(counts, len(counts))
    missing = counts["zz"]
    print(missing, "zz" in counts, "nope" in counts, counts.get("nope"), counts)


def lists_and_sets() -> None:
    groups: defaultdict[int, list[str]] = defaultdict(list)
    for w in ["x", "yy", "zz", "a", "bbb"]:
        groups[len(w)].append(w)
    print(groups)
    for size, found in groups.items():
        print(size, found)
    for size in groups:
        print(size, len(groups[size]))
    tags: defaultdict[str, set[int]] = defaultdict(set)
    tags["a"].add(1)
    tags["a"].add(1)
    tags["b"].add(2)
    print(tags)


def other_scalars() -> None:
    totals: defaultdict[str, float] = defaultdict(float)
    totals["x"] += 0.5
    totals["x"] += 0.25
    print(totals)
    print(totals["y"])
    names: defaultdict[int, str] = defaultdict(str)
    names[1] += "ab"
    names[1] += "c"
    print(names)
    print(names[2] == "")
    flags: defaultdict[str, bool] = defaultdict(bool)
    print(flags["a"])
    print(flags)


def containers() -> None:
    nested: defaultdict[str, dict[str, int]] = defaultdict(dict)
    nested["a"]["b"] = 1
    print(nested)
    queues: defaultdict[int, deque[int]] = defaultdict(deque)
    queues[1].append(5)
    queues[1].appendleft(4)
    print(queues)
    tallies: defaultdict[str, Counter[str]] = defaultdict(Counter)
    tallies["a"].update(["x", "x", "y"])
    print(tallies)
    ordered: defaultdict[str, OrderedDict[str, int]] = defaultdict(OrderedDict)
    ordered["a"]["k"] = 1
    print(len(ordered), len(ordered["a"]))


def changes() -> None:
    counts: defaultdict[str, int] = defaultdict(int)
    counts["zz"] += 1
    counts["b"] += 1
    del counts["zz"]
    counts["a"] = 10
    print(counts.pop("b"))
    print(counts.setdefault("q", 7))
    print(counts)
    try:
        del counts["gone"]
    except KeyError as e:
        print("missing", e)
    counts.clear()
    print(counts, len(counts))


def main() -> None:
    scalars()
    lists_and_sets()
    other_scalars()
    containers()
    changes()


if __name__ == "__main__":
    main()
