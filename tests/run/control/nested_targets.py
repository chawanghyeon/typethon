def pairs() -> list[tuple[int, tuple[str, int]]]:
    return [(1, ("a", 10)), (2, ("b", 20))]


def main() -> None:
    a, (b, c) = 1, ("x", 2)
    print(a, b, c)
    for i, (name, size) in pairs():
        print(i, name, size)
    for k, (m, (n, o)) in [(1, (2, (3, "z")))]:
        print(k, m, n, o)
    x, (y, z), w = 1, (2, 3), 4
    print(x, y, z, w)
    left, (first, *rest) = "s", [1, 2, 3]
    print(left, first, rest)
    for idx, (u, v) in enumerate([(5, 6), (7, 8)]):
        print(idx, u, v)


if __name__ == "__main__":
    main()
