from collections import OrderedDict


def main() -> None:
    d: OrderedDict[str, int] = OrderedDict()
    d["a"] = 1
    d["b"] = 2
    d["c"] = 3
    d.move_to_end("a")
    print(len(d), "a" in d, d["a"], d.get("z"), d.get("z", 5), list(d), list(d.items()), sum(d.values()))
    d.move_to_end("c", last=False)
    print(list(d.keys()), d.popitem(), d.popitem(last=False), list(d.items()))
    for k, v in d.items():
        print(k, v)
    e = OrderedDict([("x", 1), ("y", 2)])
    f = OrderedDict([("y", 2), ("x", 1)])
    print(e == f, e == e.copy(), e != f)
    del e["x"]
    print(list(e), d.setdefault("q", 7), d.pop("q"), d.pop("q", 0))


if __name__ == "__main__":
    main()
