from collections import Counter, OrderedDict, deque


def main() -> None:
    names = {"a": "x", "b": "y", "c": "x"}
    print(Counter(names.values()).most_common(3), Counter(names.keys()), Counter(names.items()))
    print(Counter(range(3)), Counter(zip("aab", [1, 1, 2], strict=True)), Counter(enumerate("ab")))
    print(Counter(reversed("abb")), deque(names.values()))
    counts = Counter(names.values())
    counts.update(names.values())
    counts.subtract(names.keys())
    print(counts, OrderedDict(names.items()), OrderedDict(zip("ab", range(2), strict=True)))
    lists = {1: [3, 4], 2: [5]}
    print(Counter(len(v) for v in lists.values()))


if __name__ == "__main__":
    main()
