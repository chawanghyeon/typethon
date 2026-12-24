low = 0
high = 10


def pair() -> tuple[str, int]:
    return "a", 2


def scan(xs: list[int]) -> None:
    global low, high
    low, high = pair()
    low, high = xs


def main() -> None:
    scan([4, 1])
    print(low, high)


if __name__ == "__main__":
    main()
