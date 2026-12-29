from collections import Counter, OrderedDict, deque


def tally(rows: list[tuple[str, str]]) -> None:
    seen = {}
    for state, kind in rows:
        seen.setdefault(state, Counter())[kind] += 1
    for state, counts in seen.items():
        print(state, counts.most_common(1), counts)


def recent(rows: list[tuple[str, str]]) -> None:
    last = {}
    for state, kind in rows:
        if state not in last:
            last[state] = deque(maxlen=2)
        last[state].append(kind)
    print({state: list(kinds) for state, kinds in last.items()})


def ordered(rows: list[tuple[str, str]]) -> None:
    groups = {}
    for state, kind in rows:
        group = groups.setdefault(state, OrderedDict())
        group[kind] = len(group)
    for state in groups:
        print(state, list(groups[state].items()))


def words(lines: list[str]) -> None:
    by_size = {}
    for line in lines:
        by_size.setdefault(len(line), Counter()).update(line.split())
    print(by_size[5]["a"], sorted(by_size))


def main() -> None:
    rows = [("a", "x"), ("a", "y"), ("b", "x"), ("a", "x")]
    tally(rows)
    recent(rows)
    ordered(rows)
    words(["a b a", "c", "a b c"])


if __name__ == "__main__":
    main()
