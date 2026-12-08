from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def main() -> None:
    xs = [1]
    b = 2
    xs[0], b = b, 3
    print(xs, b)
    i = 0
    ys = [2, 5, 9]
    i, ys[i] = ys[i], i
    print(i, ys)
    grid = [["a", "b", "c"], ["d", "e", "f"]]
    r = 1
    grid[r][0], grid[r][2] = grid[r][2], grid[r][0]
    print(grid)
    d = {"a": [1], "b": [2]}
    d["a"], d["b"] = d["b"], d["a"]
    print(d)
    p = Point(1, 2)
    p.x, p.y = p.y, p.x
    counts = {"k": 0}
    counts["k"], p.x = p.x + 5, counts["k"]
    print(p, counts)


if __name__ == "__main__":
    main()
