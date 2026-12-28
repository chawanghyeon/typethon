from collections import ChainMap, OrderedDict


def reading() -> None:
    cm: ChainMap[str, int] = ChainMap({"a": 1, "b": 2}, {"b": 20, "c": 30}, {"d": 400})
    print(cm["a"], cm["b"], cm["c"], cm["d"])
    print("a" in cm, "z" in cm, len(cm), cm.get("z"), cm.get("c"))
    print(list(cm), list(cm.keys()))
    print(list(cm.values()), list(cm.items()))
    print(cm)
    print(len(cm.maps), cm.maps[1])
    try:
        print(cm["z"])
    except KeyError as e:
        print("missing", e)


def writing() -> None:
    cm: ChainMap[str, int] = ChainMap({"a": 1}, {"b": 2})
    cm["b"] = 5
    cm["c"] = 7
    print(cm, cm.maps[0], cm.maps[1])
    del cm["c"]
    print(cm)
    try:
        del cm["a_gone"]
    except KeyError as e:
        print(e)
    print(cm.pop("b"), cm)
    print(cm.setdefault("q", 9), cm.setdefault("a", 100), cm)
    print(cm.popitem(), cm)
    cm.clear()
    print(cm, len(cm))


def children() -> None:
    base: ChainMap[str, int] = ChainMap({"x": 1, "y": 2})
    child = base.new_child()
    child["x"] = 10
    print(child["x"], child["y"], child, len(child.maps))
    back = child.parents
    print(back["x"], back)
    empty: ChainMap[str, int] = ChainMap()
    print(empty, len(empty), empty.maps)
    empty["k"] = 1
    print(empty, list(empty))


def scopes() -> None:
    scope: ChainMap[str, int] = ChainMap({"depth": 0, "top": 1})
    for depth in range(1, 4):
        scope = scope.new_child()
        scope["depth"] = depth
    while len(scope.maps) > 1:
        print(scope["depth"], scope["top"], len(scope.maps))
        scope = scope.parents
        scope["top"] = scope["top"] + 10
    print(scope)
    scope = scope.parents
    print(scope, len(scope.maps))


def other_maps() -> None:
    ordered: OrderedDict[str, int] = OrderedDict()
    ordered["a"] = 1
    ordered["b"] = 2
    ordered["c"] = 3
    ordered.move_to_end("a")
    print(ordered)
    ordered.move_to_end("c", last=False)
    print(ordered)
    print(ordered.popitem(), ordered.popitem(last=False), ordered)


def main() -> None:
    reading()
    writing()
    children()
    scopes()
    other_maps()


if __name__ == "__main__":
    main()
