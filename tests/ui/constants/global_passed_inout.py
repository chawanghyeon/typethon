from typethon import inout

PRIMES = [2, 3, 5]


def grow(xs: inout[list[int]]) -> None:
    xs.append(7)


def main() -> None:
    grow(PRIMES)
    print(PRIMES)


if __name__ == "__main__":
    main()
