def main() -> None:
    xs = [0.0, -0.0, 2.5, -1.0, 1e300, -1e-300, 2.5]
    print(sorted(xs), sorted(xs, reverse=True))
    xs.sort()
    print(xs)
    pairs = [(1.5, "b"), (0.5, "z"), (1.5, "a"), (-0.0, "m"), (0.0, "m")]
    pairs.sort(reverse=True)
    grid = [[2.0, 1.0], [1.0], [-0.0, 3.0], [0.0, 2.0]]
    grid.sort()
    print(pairs, grid)
    ints = [3, 1, 2, 1]
    ints.sort(reverse=True)
    print(ints, sorted(["b", "a", "c"], reverse=True), sorted([True, False, True]))
    print(sorted([5.0]), sorted([0.5, 0.25]))


if __name__ == "__main__":
    main()
