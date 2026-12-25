from datetime import date

from days import after, first

_Date = date


def shown(day: _Date) -> str:
    return day.isoformat()


def main() -> None:
    print(shown(first()), shown(after(_Date(2024, 2, 28), 2)))


if __name__ == "__main__":
    main()
