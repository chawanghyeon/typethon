def gcd(a: int, b: int) -> int:
    while 1:
        if b == 0:
            return a
        a, b = b, a % b


def halved(n: int) -> int:
    while "again":  # type: ignore
        if n % 2:
            return n
        n //= 2


def first_square_over(limit: int) -> int:
    k = 0
    while 1:
        k += 1
        if k * k > limit:
            break
    return k


def never(n: int) -> int:
    while 0:
        n += 1
    while False:
        n += 1
    return n


def main() -> None:
    print(gcd(48, 18), halved(40), first_square_over(50), never(3))
    seen = 0
    while 2.5:
        seen += 1
        if seen < 3:
            continue
        break
    print(seen)


if __name__ == "__main__":
    main()
