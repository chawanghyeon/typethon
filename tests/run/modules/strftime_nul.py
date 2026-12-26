import time
from datetime import date, datetime


def stamped(form: str) -> str:
    try:
        return time.strftime(form, (2024, 1, 2, 3, 4, 5, 1, 2, 0))
    except ValueError as e:
        return str(e)


def main() -> None:
    for form in ("%Y\0%m", "\0%Y", "ab\0", "\0", "%d\0\0%H", "", "%Y"):
        made = datetime(2024, 1, 2, 3, 4).strftime(form)
        print(repr(stamped(form)), repr(made), repr(date(2024, 1, 2).strftime(form)))


if __name__ == "__main__":
    main()
