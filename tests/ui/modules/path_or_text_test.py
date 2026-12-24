from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from pathlib import Path


class Color(Enum):
    RED = "r"


def shown(value: str | Path) -> str:
    if isinstance(value, (str, Path)):
        return "text"
    return "other"


def when(value: date | datetime | int) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def main() -> None:
    print(shown("a"), shown(Path("b")))
    print(when(date(2024, 1, 2)), when(3), when(datetime(2024, 1, 2, 3)))


if __name__ == "__main__":
    main()
