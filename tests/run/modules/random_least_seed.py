import random


def main() -> None:
    for n in (
        -(2**62) * 2,
        -9223372036854775807,
        9223372036854775807,
        -1,
        0,
        1,
        -(2**32),
        2**32,
        -(2**32) - 1,
        -5,
        -(2**32) + 1,
    ):
        r = random.Random(n)
        random.seed(n)
        print(n, r.random(), random.random())


if __name__ == "__main__":
    main()
