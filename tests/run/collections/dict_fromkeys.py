def distinct(words: list[str]) -> list[str]:
    return list(dict.fromkeys(words))


def main() -> None:
    xs = ["b", "a", "b", "c", "a"]
    print(list(dict.fromkeys(xs)), sorted(dict.fromkeys(xs)), sorted(set(dict.fromkeys(xs))))
    print(len(list(dict.fromkeys([3, 1, 3, 2, 1]))), list(dict.fromkeys([3, 1, 3, 2, 1])))
    long = ["w" * 20, "x" * 20, "w" * 20, "y"]
    print(distinct(long), distinct([]), long)
    print(dict.fromkeys(xs, 0))
    size = 5
    print(dict.fromkeys(xs, size), dict.fromkeys(xs, "v" * 20), dict.fromkeys(range(3), True))
    print(dict.fromkeys(["k" * 20, "j"], (1, "a")))
    counts = dict.fromkeys(xs, 0)
    for x in xs:
        counts[x] += 1
    print(counts)
    print(len(dict.fromkeys(xs, -1.5)))


if __name__ == "__main__":
    main()
