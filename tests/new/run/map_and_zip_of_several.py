def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    a, b = map(int, "1 2".split())
    print(a, b)
    x, y = map(list, ["ab", "cd"])
    print(x, y)
    for row in map(list, zip([1, 2], [3, 4])):
        print(row)
    print([sum(r) for r in map(list, zip(*[[1, 2], [3, 4]]))])
    print(list(map(add, [1, 2], [10, 20])), list(map(lambda p, q: f"{p}{q}", "ab", [1, 2])))
    print(list(map(tuple, ["ab"])), [len(s) for s in map(set, ["aab", "b"])])


if __name__ == "__main__":
    main()
