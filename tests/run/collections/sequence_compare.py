def main() -> None:
    xs = [1, 2, 3]
    ys = [1, 2]
    print(xs == ys, xs != ys, xs < ys, xs <= ys, xs > ys, xs >= ys)
    print(ys == [1, 2], ys < [1, 3], [2] > [1, 9, 9], [] < [0], ys > [])
    words = ["b", "a"]
    print(words < ["b", "b"], words == ["b", "a"], sorted(words) < words)
    grid = [[1, 2], [3]]
    print(grid == [[1, 2], [3]], grid < [[1, 2], [4]], grid > [[1]], grid[0] < grid[1])
    big = 1e308 * 10.0
    floats = [1.5, big - big]
    print(floats == [1.5, 2.0], floats < [2.0], floats <= [1.5, 2.0], floats >= [1.5, 2.0])
    print([True, False] < [True, True], True > False, False <= False)
    pair = (1, "b")
    print(pair == (1, "b"), pair < (1, "c"), pair > (0, "z"), pair <= (1, "b"), pair != (2, "a"))
    point = (1.5, 2)
    print(point < (1.5, 3), point == (1.5, 2), point >= (2.0, 0))
    nested = ([1], (2, "x"))
    print(nested == ([1], (2, "x")), nested < ([1], (2, "y")), nested > ([0, 9], (9, "z")))
    print(1 < 2 < 3, [1] < [2] < [3], (1, 2) <= (1, 2) < (1, 3))
    pairs = [(2, "a"), (1, "b")]
    print(pairs[0] > pairs[1], max(len(p[1]) for p in pairs))


if __name__ == "__main__":
    main()
