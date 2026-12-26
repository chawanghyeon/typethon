from datetime import UTC, datetime, timedelta


def scaled(big: timedelta) -> None:
    for f in (1.5, 3.0, 1e6, 1e200, 1e25):
        try:
            print(big * f)
        except OverflowError as e:
            print(e)
        try:
            print(big / (1 / f))
        except OverflowError as e:
            print(e)


def whole() -> None:
    for days in (10**12, 2**62, 3 * 10**9, 10**9):
        try:
            print(timedelta(days=days))
        except OverflowError as e:
            print(e)


def refused() -> None:
    big = timedelta(days=999999999)
    for n in (2, 3, 10**6, 2**62):
        try:
            print(big * n)
        except OverflowError as e:
            print(e)
    for days in (1e12, 1e10, 1e300):
        try:
            print(timedelta(days=days))
        except OverflowError as e:
            print(e)


def main() -> None:
    scaled(timedelta(days=999999999))
    whole()
    refused()
    for divisor in (1e-5, 3e-6, 0.00007, 5e-324, 1e300, -0.3, 2.0**52, 2.0**60, -(2.0**66)):
        try:
            made = timedelta(days=1000, microseconds=7) / divisor
            print(divisor, made.days, made.seconds, made.microseconds)
        except OverflowError as e:
            print(divisor, e)
    print(timedelta.max * 2.0**-67, timedelta.max * -(2.0**-67), timedelta.max * 2.0**-68)
    print(timedelta.max / 2.0**67, timedelta.max / 2.0**66)
    print(timedelta(0) / timedelta(days=-1), timedelta(0) / 5e-324, timedelta(0) / -5e-324)
    for k in range(1, 60, 2):
        wide = timedelta(days=200000, microseconds=k)
        print(k, repr(wide / timedelta(microseconds=7 * k + 3)), repr(timedelta(microseconds=k) / -wide))
        print(k, repr(timedelta(days=90000000, microseconds=k * 1001).total_seconds()))
        at = datetime(9000 + k, 1, 2, 3, 4, 5, 100001 * k % 1000000, UTC)
        print(repr(at.timestamp()), repr(datetime(2000 + k, 1, 2, 3, 4, 5, 100001 * k % 1000000).timestamp()))
        print(repr((2**62 + k) / (3 * k)), repr(k / (2**62 + k)), repr((2**60 + k) / 2**20))


if __name__ == "__main__":
    main()
