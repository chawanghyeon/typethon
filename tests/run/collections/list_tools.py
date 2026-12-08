def main() -> None:
    n = 4
    dist = [-1] * n
    done = n * [False]
    pair = [1, 2] * 2
    print(dist, done, pair, [0] * 0, [7] * -2)
    print("-" * 10, 3 * "ab", "x" * 0)
    for dr in (-1, 0, 1):
        for name in ("kim", "lee"):
            print(dr, name)
    xs = [3, 1, 2]
    xs.reverse()
    print(xs)
    xs.sort()
    print(xs)
    xs.sort(reverse=True)
    print(xs)
    words = ["pear", "Apple", "fig", "apple"]
    print(sorted(words), sorted(words, reverse=True), words)
    counts = {"b": 2, "a": 1, "c": 3}
    print(sorted(counts), sorted([True, False, True]))


if __name__ == "__main__":
    main()
