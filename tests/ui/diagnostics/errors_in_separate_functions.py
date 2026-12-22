def first() -> int:
    x: int = "a"
    return x


def second() -> str:
    y: str = 1
    return y


def third(xs: list[int]) -> None:
    xs = [1]
    print(xs)


def main() -> None:
    zs = [1]
    total = zs
    print(zs, total, first(), second())


if __name__ == "__main__":
    main()
