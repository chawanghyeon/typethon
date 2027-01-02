from collections import ChainMap, Counter, OrderedDict, defaultdict, deque

made: list[int] = []


class Tag:
    def __init__(self) -> None:
        global made
        made.append(1)
        self.n: int = 0

    def __repr__(self) -> str:
        return f"Tag({self.n})"


def main() -> None:
    d: defaultdict[str, Tag] = defaultdict(Tag)
    d["a"].n += 1
    print(d, len(made))
    print(defaultdict(list, {"a": [1]}), dict(ChainMap({"a": 1}, {"b": 2})))
    xs = [0]
    q = deque([1, 2])
    xs += q
    xs += (3, 4)
    xs += {5}
    xs += [x * 2 for x in q]
    print(xs)
    ws = ["a"]
    ws += "bc"
    ws += {"d": 1}
    print(ws)


if __name__ == "__main__":
    main()
