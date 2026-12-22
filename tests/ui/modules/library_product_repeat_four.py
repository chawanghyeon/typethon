from itertools import product


def main() -> None:
    xs = [1, 2]
    print(list(product(xs, repeat=4)))


if __name__ == "__main__":
    main()
