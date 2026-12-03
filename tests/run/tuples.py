def divide(a: int, b: int) -> tuple[int, int]:
    return a // b, a % b


def min_max(xs: list[int]) -> tuple[int, int]:
    lo = xs[0]
    hi = xs[0]
    for x in xs:
        lo = min(lo, x)
        hi = max(hi, x)
    return (lo, hi)


def split_name(full: str) -> tuple[str, str]:
    parts = full.split()
    return parts[0] + "", parts[-1] + ""


def main() -> None:
    q, r = divide(17, 5)
    print(q, r, divide(-7, 2))
    pair = min_max([4, -2, 9, 3])
    print(pair, pair[0], pair[1])
    first, last = split_name("Ada King Lovelace")
    print(first, last, len(first + last))
    named = split_name("Grace Hopper")
    print(named[0], named)
    a, b = 1, 2
    a, b = b, a
    print(a, b)
    pairs: list[tuple[str, int]] = [("x", 1), ("y", 2)]
    pairs.append(("z", 3))
    for name, n in pairs:
        print(name, n * 10)
    print(pairs)
    counts = {"a": 3, "b": 1}
    for k, v in counts.items():
        print(k, v)
    for k, v in counts.items():
        if v > 1:
            print("big", k)
    a, b = b, a + b
    print(counts, a, b)
    groups: dict[str, list[int]] = {"odd": [1], "even": [2]}
    for key, members in groups.items():
        members.append(len(key))
    print(groups)
    for i, w in enumerate(["p", "q"]):
        print(i, w)
    nested = (1, ("two", 3.5), [4])
    print(nested, nested[1][0])
    single = (7,)
    print(single, single[0])


if __name__ == "__main__":
    main()
