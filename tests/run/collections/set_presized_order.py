def main() -> None:
    d = {16: 0, 1: 0, 2: 0, 3: 0, 4: 0}
    xs = [16, 1, 2, 3, 4]
    s = set(xs)
    print(set(d), frozenset(d), s, {*s}, {*d}, {*xs}, {*frozenset(xs)})
    print({*s, 33, 48}, {33, *d, *s}, {*xs, *d})
    for k in range(40, 60, 3):
        d[k] = k
    for k in range(43, 60, 6):
        del d[k]
    print(set(d), {*d, 5}, {7, *d})
    print(set(d.keys()), set({k: 1 for k in range(64, 0, -9)}))
    empty: dict[int, str] = {}
    print(set(empty), {*empty, 3}, len({*empty, *s}))
    names = {"a": 1, "b": 2}
    print(sorted(set(names)), sorted({*names, "c"}), len({*{(1, 2), (3, 4)}, (1, 2)}))


if __name__ == "__main__":
    main()
