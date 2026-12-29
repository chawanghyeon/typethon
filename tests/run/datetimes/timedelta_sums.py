from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta


@dataclass
class Shift:
    name: str
    spent: timedelta


def spans(n: int) -> Iterator[timedelta]:
    for i in range(n):
        yield timedelta(hours=i, microseconds=i)


def main() -> None:
    xs = [timedelta(minutes=5), timedelta(seconds=-1), timedelta(days=2)]
    print(sum(xs, timedelta()), sum(xs, timedelta(0)), sum(xs, start=timedelta(hours=1)))
    shifts = [Shift("a", timedelta(hours=1)), Shift("b", timedelta(hours=2, minutes=30))]
    print(sum((s.spent for s in shifts), timedelta()), sum([s.spent for s in shifts], timedelta()))
    print(sum(spans(4), timedelta()), sum((x for x in xs if x > timedelta(days=9)), timedelta()))
    print(sum({"a": xs[0], "b": xs[1]}.values(), timedelta()).total_seconds(), sum((xs[0], xs[2]), timedelta()))
    try:
        print(sum([timedelta.max, timedelta(days=1), timedelta(days=-5)], timedelta()))
    except OverflowError as e:
        print(e)
    try:
        print(sum((t for t in (timedelta.max, timedelta(days=1))), timedelta()))
    except OverflowError as e:
        print(e)


if __name__ == "__main__":
    main()
