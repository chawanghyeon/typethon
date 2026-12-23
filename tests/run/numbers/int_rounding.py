def rounded(n: int, digits: int) -> str:
    return str(round(n, digits))


def main() -> None:
    values = [0, 5, 15, 25, 35, -5, -15, -25, 49, 51, 149, 150, 151, 250, -250, 1234567, 10**18, 9 * 10**18]
    for digits in (3, 0, -1, -2, -3, -18, -20, -100):
        print(digits, [rounded(n, digits) for n in values])
    print(
        rounded(-9223372036854775807 - 1, -2),
        rounded(9223372036854775807, -2),
        rounded(4 * 10**18, -19),
        rounded(-(4 * 10**18), -19),
    )
    print(rounded(5 * 10**18, -19), round(1250, -2) + 1)


if __name__ == "__main__":
    main()
