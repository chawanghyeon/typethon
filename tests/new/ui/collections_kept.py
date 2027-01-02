from collections import ChainMap, defaultdict, deque


def first(table: defaultdict[str, int]) -> int:
    return table["a"]


def loops() -> None:
    q = deque([1, 2, 3])
    for x in q:
        q.append(x)
    print(q)


def chains() -> None:
    left = {"a": 1}
    chain = ChainMap(left, {"b": 2})
    left["a"] = 2
    print(chain)


def main() -> None:
    loops()
    chains()
    print(first(defaultdict(int)))


if __name__ == "__main__":
    main()
