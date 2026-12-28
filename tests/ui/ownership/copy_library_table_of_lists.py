from collections import ChainMap, defaultdict, deque


def main() -> None:
    groups: defaultdict[str, list[int]] = defaultdict(list)
    groups["a"].append(1)
    twin = groups.copy()
    twin["a"].append(2)
    rows: deque[list[int]] = deque([[1], [2]])
    others = rows.copy()
    others[0].append(3)
    names: ChainMap[str, int] = ChainMap({"a": 1})
    more = names.copy()
    more["a"] = 2
    print(len(twin), len(others), len(more))


if __name__ == "__main__":
    main()
