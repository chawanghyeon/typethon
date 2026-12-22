from itertools import product


def numbers() -> list[int]:
    return [1, 2]


def main() -> None:
    print(list(product(numbers(), repeat=2)))


if __name__ == "__main__":
    main()
