import string
from statistics import (
    StatisticsError,
    fmean,
    mean,
    median,
    median_high,
    median_low,
    mode,
    pstdev,
    pvariance,
    stdev,
    variance,
)
from textwrap import dedent


def main() -> None:
    data = [2.5, 3.5, 1.0, 4.0, 4.0]
    print(mean(data), fmean(data), median(data), median_low(data), median_high(data))
    print(median([1.0, 2.0, 3.0, 4.0]), median_low([1.0, 2.0, 3.0, 4.0]), median_high([1.0, 2.0, 3.0, 4.0]))
    print(mode([1, 2, 2, 3, 3]), mode(["a", "b", "b"]), mode([5]))
    print(pvariance([1.0, 2.0, 3.0, 4.0]), variance([1.0, 2.0, 3.0, 4.0]))
    print(pstdev([2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]), stdev([1.0, 3.0, 5.0]))
    empty: list[float] = []
    try:
        mean(empty)
    except StatisticsError as e:
        print(e)
    try:
        variance([1.0])
    except StatisticsError as e:
        print(e)
    try:
        median(empty)
    except ValueError as e:
        print(e)
    print(string.ascii_lowercase, string.ascii_uppercase[:5], string.digits, string.hexdigits)
    print(string.octdigits, string.punctuation, repr(string.whitespace), len(string.printable))
    text = dedent("""\
        first
          second
        third
    """)
    print(text)
    print(repr(dedent("   a\n    b\n\n  \n   c")), repr(dedent("x\n  y")), repr(dedent("\t\ta\n\t b")))


if __name__ == "__main__":
    main()
