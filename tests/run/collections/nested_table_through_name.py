def nested(pairs: list[tuple[str, str]]) -> dict[str, dict[str, float]]:
    table = {}
    for a, b in pairs:
        line = table.setdefault(a, {})
        line[b] = line.get(b, 0.0) + 1.5
    return table


def lists(pairs: list[tuple[str, int]]) -> int:
    groups = {}
    for name, n in pairs:
        row = groups.setdefault(name, [])
        row.append(n)
    return sum(len(r) for r in groups.values())


def deep(pairs: list[tuple[str, int]]) -> int:
    tree = {}
    for name, n in pairs:
        branch = tree.setdefault(name, {})
        leaf = branch.setdefault(n, [])
        leaf.append(name)
    return len(tree)


def read(pairs: list[tuple[str, int]]) -> int:
    groups = {}
    for name, n in pairs:
        if name not in groups:
            groups[name] = []
        row = groups[name]
        row.append(n)
    return len(groups)


def main() -> None:
    print(nested([("a", "b"), ("a", "b"), ("c", "d")]), lists([("a", 1)]), deep([("a", 1)]), read([("a", 1)]))


if __name__ == "__main__":
    main()
