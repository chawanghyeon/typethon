PRIMES = [2, 3, 5]


def grown() -> list[int]:
    more = PRIMES
    more.append(7)
    return more.copy()
