from collections import Counter, OrderedDict, defaultdict, deque


class Table:
    def __init__(self) -> None:
        self.rows: dict[str, list[int]] = defaultdict(list)


def grouped(words: list[str]) -> dict[int, list[str]]:
    found: dict[int, list[str]] = defaultdict(list)
    for w in words:
        found[len(w)].append(w)
    return found


def counted(words: list[str]) -> dict[str, int]:
    seen: dict[str, int] = defaultdict(int)
    for w in words:
        seen[w] += 1
    return dict(seen)


def counts(words: list[str]) -> dict[str, int]:
    seen = Counter(words)
    return dict(seen)


def main() -> None:
    t = Table()
    t.rows["a"].append(1)
    print(t.rows["a"], grouped(["a", "bb"]), counted(["a", "a"]), counts(["a"]))
    queue: list[int] = deque([1])
    print(queue)


if __name__ == "__main__":
    main()
