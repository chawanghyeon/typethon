def show(start: list[int], keys: list[int]) -> None:
    d = {k: str(k) for k in keys}
    d[-9] = ""
    del d[-9]
    s = set(start)
    fixed = frozenset(start)
    print(s.union(d), fixed.union(d), s.union(d, [7]), s.union(keys))
    print(s.difference(d), fixed.difference(d), s.difference(d, [start[0]]), s.difference(keys))
    print(s.intersection(d), s.intersection(keys, d), s.symmetric_difference(d), fixed.symmetric_difference(d))
    print(s.issubset(d), s.issuperset(d), s.isdisjoint(d), set(keys).issubset(d), set(keys).issuperset(d))
    filled, less, both, toggled = s.copy(), s.copy(), s.copy(), s.copy()
    filled.update(d)
    less.difference_update(d)
    both.intersection_update(d)
    toggled.symmetric_difference_update(d)
    print(filled, less, both, toggled)


def main() -> None:
    show([16], [1, 2, 3, 4])
    show([16, 1, 2, 3, 4], [5, 6])
    show([16, 1, 2, 3, 4], [3, 24, 8, 0, 40])
    show([-1, 100], [n * 37 % 101 for n in range(25)])
    show([n * 16 for n in range(12)] + [1, 2, 3], [n * 8 for n in range(30, 0, -1)])
    empty: set[int] = set()
    empty.update({16: "x", 1: "x", 2: "x", 3: "x", 4: "x"})
    print(empty)
    names = {"a", "b"}
    print(sorted(names.union({"c": 1})), sorted(names.difference({"a": 1})), names.isdisjoint({"b": 2}))


if __name__ == "__main__":
    main()
