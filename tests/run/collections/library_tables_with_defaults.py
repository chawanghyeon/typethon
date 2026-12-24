from collections import ChainMap, Counter, OrderedDict, defaultdict


def main() -> None:
    c = Counter(["a", "b", "a"])
    again = c.copy()
    again["z"] = 9
    print(c, again.popitem(), again.setdefault("q", 4), again.setdefault("a", 7), again == c)
    d: defaultdict[str, int] = defaultdict(int)
    d.update({"a": 1, "b": 2})
    e: defaultdict[str, int] = defaultdict(int)
    e.update(d)
    e["c"] += 1
    print(d == e, e.popitem(), d == e, e.get("zz", 5), e)
    e.update(d)
    more: OrderedDict[str, int] = OrderedDict()
    more.update({"x": 1})
    more.update(more.copy())
    e.update(more)
    print(e, more)
    m = ChainMap({"a": "1"}, {"b": "2"})
    print(m.get("b", "") + m.get("c", "?"), m.pop("a", "0"), m.pop("b", "none"), m.pop("b", None))
    lists: defaultdict[str, list[str]] = defaultdict(list)
    lists["k"].append("v")
    for item in lists.get("k", []):
        print(item)
    print(lists.get("none", ["d"]))
    print(len(lists.pop("k", [])), len(lists))


if __name__ == "__main__":
    main()
