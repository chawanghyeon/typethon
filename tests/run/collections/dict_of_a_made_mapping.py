from collections import ChainMap, Counter, OrderedDict, defaultdict
from collections.abc import Iterator


class Box:
    def __init__(self) -> None:
        self.xs: dict[str, list[int]] = {"a": [1]}


def pairs() -> Iterator[tuple[str, int]]:
    print("pairs")
    yield "a", 1
    yield "b", 2


def table() -> dict[str, int]:
    print("table")
    return {"z": 1}


def groups(words: list[str]) -> defaultdict[str, list[str]]:
    by: defaultdict[str, list[str]] = defaultdict(list)
    for w in words:
        by[w[0]].append(w)
    return by


def rows() -> list[tuple[str, int]]:
    print("rows")
    return [("q", 3)]


def main() -> None:
    print(dict(Counter("hello")), dict(pairs()), dict(table()), dict(rows()))
    g = dict(groups(["ab", "ac", "b"]))
    g["n"] = ["x"]
    print(g, dict(groups(["ab"]), z=["q"]))
    print(dict(OrderedDict([("a", 1)])), dict(ChainMap({"a": 1}, {"b": 2})))
    print(dict(Counter(a=2) + Counter(a=1, b=1)), dict(Counter("aab").most_common(1)))
    print(
        {**dict(Counter("xyx"))},
        sorted((Counter("ab") + Counter("a")).items()),
        dict(zip("ab", [1, 2], strict=True)),
        dict(enumerate("ab")),
    )
    print(len(dict(Counter("abca"))), sorted(dict(Counter("abca")).items()))


if __name__ == "__main__":
    main()
