from collections import defaultdict


def made() -> dict[str, int]:
    return {"a": 1}


def pairs() -> list[tuple[str, int]]:
    return [("x", 1), ("y", 2)]


def main() -> None:
    first = dict(made())
    first["b"] = 2
    copied = dict(first)
    copied["c"] = 3
    print(first, copied, dict(pairs()), dict(made().items()))
    print(dict(made(), z=3), dict(first, z=4), dict(a=1, b=2), dict(pairs(), x=5), dict(first, **made()))
    lists = {"k": [1, 2]}
    fresh = dict({"k": [3]})
    print(lists, fresh)
    counts: defaultdict[str, int] = defaultdict(int)
    counts["n"] += 2
    print(dict(counts))


if __name__ == "__main__":
    main()
