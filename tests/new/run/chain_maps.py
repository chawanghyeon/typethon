from collections import ChainMap, defaultdict


def main() -> None:
    c = ChainMap({"a": 1}, {"b": 2}, {"b": 3, "c": 4})
    print(c, c["b"], len(c), list(c), "c" in c, "z" in c, c.get("z"), c.get("z", 9))
    c["c"] = 7
    print(c["c"], sorted(c.items()), dict(c), c.maps[0], list(c.keys()), sum(c.values()))
    child = c.new_child()
    child["a"] = 50
    print(child["a"], child.parents["a"])
    empty: ChainMap[str, int] = ChainMap()
    empty["x"] = 1
    print(empty)
    try:
        empty.pop("y")
    except KeyError as e:
        print(e)
    d = defaultdict(int, {"a": 3})
    d["b"] += 1
    print(d)


if __name__ == "__main__":
    main()
