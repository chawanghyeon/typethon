def one(names: list[str]) -> None:
    ids = {}
    for name in names:
        if name not in ids:
            ids[name] = len(ids)
    print(ids)


def two(rows: list[tuple[str, str]]) -> None:
    groups = {}
    for a, b in rows:
        group = groups.setdefault(a, {})
        group[b] = len(group)
    print(groups)


def shifted(names: list[str]) -> None:
    ids = {}
    for name in names:
        if name in ids:
            continue
        ids[name] = 1 + len(ids)
    print(ids, sum(ids.values()))


def main() -> None:
    one(["a", "b", "a"])
    two([("a", "x"), ("a", "y")])
    shifted(["b", "c", "b"])


if __name__ == "__main__":
    main()
