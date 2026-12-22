from typethon import inout

PRIMES = [2, 3, 5]


def grow(xs: inout[list[int]]) -> int:
    xs.append(7)
    return len(xs)


COUNT = grow(PRIMES)


def main() -> None:
    print(PRIMES, COUNT)


if __name__ == "__main__":
    main()
