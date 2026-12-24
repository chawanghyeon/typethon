PRIMES = [2, 3, 5]


def main() -> None:
    global PRIMES
    more = PRIMES
    more.append(7)
    print(more, PRIMES)


if __name__ == "__main__":
    main()
