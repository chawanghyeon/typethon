from collections import Counter, OrderedDict, defaultdict


def main() -> None:
    c = Counter("abca")
    n = c.get("z", 0)
    print(n + 1, c.pop("a", 0), c.pop("z", None), c.pop("z", 7), c)
    d: defaultdict[str, list[int]] = defaultdict(list)
    d["a"].append(1)
    print(d.pop("a", []), d.pop("b", []), d.pop("b", None), len(d))
    o: OrderedDict[str, str] = OrderedDict()
    o["a"] = "x"
    print(o.get("a", "") + "!", o.pop("a", ""), o.pop("a", None))
    found: str | None = "ab"
    print(Counter(found))


if __name__ == "__main__":
    main()
