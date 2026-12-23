from itertools import product


def f() -> list[int]:
    print("once")
    return [1, 2]


def main() -> None:
    print(list(product(f(), repeat=2)))


if __name__ == "__main__":
    main()
