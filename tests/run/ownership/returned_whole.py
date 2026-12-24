from collections import defaultdict, deque

from typethon import own


def grouped(words: list[str]) -> dict[int, list[str]]:
    found: defaultdict[int, list[str]] = defaultdict(list)
    for w in words:
        found[len(w)].append(w)
    return dict(found)


def rows(count: int) -> list[list[int]]:
    waiting: deque[list[int]] = deque()
    for i in range(count):
        waiting.append([i])
    if count > 2:
        waiting.popleft()
    return list(waiting)


def kept(table: own[dict[str, list[int]]]) -> dict[str, list[int]]:
    table["z"] = [0]
    return dict(table)


def tried(count: int) -> list[list[int]]:
    made = [[i] for i in range(count)]
    try:
        made.append([count])
        return list(made)
    finally:
        print("done")


def maybe(count: int) -> dict[str, list[int]] | None:
    found = {"a": [count]}
    if count > 0:
        return dict(found)
    return None


def main() -> None:
    print(grouped(["a", "bb", "c"]))
    print(rows(4), rows(1))
    print(kept({"a": [1]}))
    print(tried(2), maybe(1), maybe(0))


if __name__ == "__main__":
    main()
