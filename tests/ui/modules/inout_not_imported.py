def f(xs: inout[list[int]]) -> None:
    xs.append(1)


def main() -> None:
    xs: list[int] = []
    f(xs)
    print(xs)


if __name__ == "__main__":
    main()
