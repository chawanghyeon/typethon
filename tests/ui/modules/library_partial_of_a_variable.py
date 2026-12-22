from functools import partial


def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    n = 1
    print(sorted([3, 1, 2], key=partial(add, n)))


if __name__ == "__main__":
    main()
