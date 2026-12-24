PRIMES = [2, 3, 5]


def grown() -> list[int]:
    global PRIMES
    more = PRIMES
    more.append(7)
    return more.copy()


def main() -> None:
    for p in PRIMES:
        print(p, grown())


if __name__ == "__main__":
    main()
