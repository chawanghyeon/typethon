def main() -> None:
    a = [[1, 2], []]
    b = [[1.0, 2.0], []]
    print(a == b)
    print({1: 2} == {1: 2.0}, {1, 2} == {1.0, 2.0})
    c: tuple[int, ...] = (1, 2)
    d: tuple[float, ...] = (1.0, 2.0)
    print(c == d, c == (1, 2.0), (1.0, 2) != c, c == (1, 2, 3))


if __name__ == "__main__":
    main()
