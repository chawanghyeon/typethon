from collections import defaultdict


def i(rows: list[tuple[str, int]]) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = {}
    for k, v in rows:
        groups.setdefault(k, []).append(v)
    return groups


def j(rows: list[tuple[str, int]]) -> dict[str, list[int]]:
    groups = defaultdict(list)
    for k, v in rows:
        groups[k].append(v)
    return dict(groups)


def main() -> None:
    print(i([("a", 1), ("b", 2), ("a", 3)]))
    print(j([("a", 1), ("b", 2), ("a", 3)]))


if __name__ == "__main__":
    main()
