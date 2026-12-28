from dataclasses import dataclass
from datetime import date, datetime, timedelta

LAST: date = date(9999, 12, 30)


@dataclass
class Span:
    end: datetime
    size: timedelta


def in_a_variable(start: date, days: int) -> str:
    when = start
    try:
        when += timedelta(days=days)
    except OverflowError:
        return f"{when} stays"
    return f"{when} reached"


def in_a_field(span: Span) -> str:
    moved = Span(span.end, span.size)
    try:
        moved.size += timedelta(days=1)
        moved.end -= timedelta(days=4_000_000)
    except OverflowError as e:
        print("failed", e)
    return f"{moved.end} {moved.size}"


def in_a_list(days: list[int]) -> list[str]:
    ends = [date(9999, 12, 29), date(2024, 2, 28)]
    for i, count in enumerate(days):
        try:
            ends[i] += timedelta(days=count)
        except OverflowError:
            print("no day", count, "after", ends[i])
    return [str(end) for end in ends]


def in_a_dict() -> str:
    sizes = {"a": timedelta(days=999_999_999)}
    for hours in [3, 30]:
        try:
            sizes["a"] += timedelta(hours=hours)
        except OverflowError:
            print("too long after", hours)
    return str(sizes["a"])


def in_a_module_value(days: int) -> None:
    global LAST
    try:
        LAST += timedelta(days=days)
    except OverflowError:
        print("no day after", LAST)


def main() -> None:
    print(in_a_variable(date(2024, 2, 28), 2))
    print(in_a_variable(date(9999, 12, 30), 2))
    print(in_a_variable(date(1, 1, 5), -9))
    print(in_a_field(Span(datetime(2024, 5, 6, 7, 8), timedelta(hours=2))))
    print(in_a_list([5, 2]))
    print(in_a_dict())
    in_a_module_value(1)
    in_a_module_value(1)
    print(LAST)


if __name__ == "__main__":
    main()
