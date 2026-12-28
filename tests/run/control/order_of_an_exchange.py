from typethon import inout, own


class Box:
    def __init__(self, names: own[list[str]]) -> None:
        self.names: list[str] = names


def taken(boxes: inout[list[Box]], at: int, words: dict[str, str], key: str) -> str:
    try:
        old, boxes[at].names = boxes[at].names, [words[key]]
        return f"old {old}"
    except (IndexError, KeyError) as e:
        return repr(e)


def places(d: inout[dict[str, list[int]]], xs: inout[list[list[int]]], key: str, at: int) -> str:
    try:
        xs[at], d[key] = d[key], xs[at]
    except (KeyError, IndexError) as e:
        return repr(e)
    return "done"


def main() -> None:
    d = {"a": 1, "b": 2}
    try:
        d["p"], d["q"] = d["q"], d["p"]
    except KeyError as e:
        print("missing", e)
    b = [Box(["x"]), Box(["y"])]
    print(taken(b, 1, {"k": "new"}, "k"), taken(b, 5, {}, "k"), taken(b, 0, {}, "k"), [box.names for box in b])
    held = {"k": [1]}
    lists = [[2], [3]]
    print(places(held, lists, "zz", 9), places(held, lists, "k", 9), places(held, lists, "zz", 0))
    print(places(held, lists, "k", 0), held, lists)
    xs = [1, 2, 3, 4]
    i = 0
    while i < len(xs) - 1:
        xs[(i := i + 1)] = i
    print(xs)
    names: dict[str, str] = {}
    name = "first"
    names[(name := name + "!")] = name
    names[(name := name + "!")] = name + "?"
    print(names)
    k = 1
    xs[(k := k + 1)] += k
    print(xs, k)


if __name__ == "__main__":
    main()
