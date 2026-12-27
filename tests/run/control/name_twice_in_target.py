def three() -> tuple[int, int, int]:
    return 2, 7, 0


def main() -> None:
    a = 0
    xs = [0, 0, 0]
    a, xs[a], a = 1, 5, 2  # noqa: PLW0128
    print(a, xs)
    ys = [0, 0, 0]
    a, ys[a], a = three()  # noqa: PLW0128
    print(a, ys)
    _, _, b = three()
    print(b)


if __name__ == "__main__":
    main()
