from datetime import date, datetime
from enum import StrEnum


class Color(StrEnum):
    RED = "red"


def shown(color: Color) -> str:
    return "text" if isinstance(color, str) else "color"


def day_of(at: datetime) -> int:
    assert isinstance(at, date)
    return at.day


def main() -> None:
    print(shown(Color.RED), day_of(datetime(2024, 5, 6)))


if __name__ == "__main__":
    main()
