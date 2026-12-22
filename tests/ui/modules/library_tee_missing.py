from itertools import tee


def main() -> None:
    first, second = tee([1, 2, 3])
    print(list(first), list(second))


if __name__ == "__main__":
    main()
