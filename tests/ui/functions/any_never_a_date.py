from datetime import date, datetime
from typing import Any


def plain(value: Any) -> str:
    if isinstance(value, (datetime, date)):
        return "a time"
    return str(value)


def main() -> None:
    print(plain(3))


if __name__ == "__main__":
    main()
