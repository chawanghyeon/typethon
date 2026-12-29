import itertools


def main() -> None:
    for size in (2, 3):
        orders = itertools.permutations(list(range(size)))
        print(next(orders))
        print(next(orders))


if __name__ == "__main__":
    main()
