def rounding() -> None:
    for x in [2.3390469603050737e181, -9.579306538282575e24, 95.0, 85.0, 5.0, 15.0, 0.5, 1234.5678, -0.0004]:
        for n in [-182, -25, -8, -3, -1, 0, 1, 2, 3]:
            print(x, n, round(x, n))


def conversions() -> None:
    low = -9223372036854775807.0 - 1.0
    print(int(low), round(low), int(-1e18), int(1e18))
    print(-9223372036854775808, -9223372036854775807 - 1 == -9223372036854775808, (1, -2)[-1])


def wide_formats() -> None:
    x = 1.5
    y = 2.0 / 3.0
    print(f"{x:.70}", f"{y:.60g}", f"{y:.80e}", f"{x:.120f}")
    print(len(f"{x:😀>300}"), len("é".ljust(500, "😀")))


def main() -> None:
    rounding()
    conversions()
    wide_formats()


if __name__ == "__main__":
    main()
