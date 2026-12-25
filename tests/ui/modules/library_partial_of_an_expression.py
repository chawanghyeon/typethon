from functools import partial


def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    n = 1
    steps = [partial(add, n + 1)]
    print(steps[0](2))


if __name__ == "__main__":
    main()
