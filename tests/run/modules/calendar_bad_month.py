import calendar
from calendar import IllegalMonthError, monthcalendar, monthrange


def counted(year: int, month: int) -> str:
    try:
        return str(monthrange(year, month)[1])
    except IllegalMonthError as e:
        return f"{e.month} {e} {e!r}"


def main() -> None:
    print(counted(2024, 2), counted(2024, 0), counted(2024, 13), sep="\n")
    try:
        print(monthcalendar(2024, 13))
    except ValueError as e:
        print(type(e).__name__, repr(e), e)
    try:
        print(calendar.monthrange(2024, -1))
    except calendar.IllegalMonthError as e:
        print(repr(e))


if __name__ == "__main__":
    main()
