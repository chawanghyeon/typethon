import json
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any


class Kind(Enum):
    FIRE = "fire"
    WATER = "water"


@dataclass
class Event:
    name: str
    at: datetime
    day: date
    price: Decimal
    kind: Kind
    path: Path
    sizes: list[int]


def plain(value: Any) -> Any:  # noqa: PLR0911
    if isinstance(value, datetime):
        return f"{value.isoformat()}Z"
    if isinstance(value, date):
        return [value.year, value.month, value.day]
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, Kind):
        return value.value
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value if isinstance(value, (str, int)) else str(value)


def named(value: Any) -> str:
    if not isinstance(value, (str, Path)):
        return "no path"
    return str(value)


def kind_of(value: Any) -> Kind | None:
    if isinstance(value, Kind):
        return value
    return Kind(value) if isinstance(value, str) else None


def main() -> None:
    event = Event("e", datetime(2024, 1, 2, 3, 4), date(2024, 5, 6), Decimal("1.5"), Kind.FIRE, Path("a/b.txt"), [1, 2])
    given = asdict(event)
    print(json.dumps(plain(given)))
    print(named(given["path"]), named(given["name"]), named(given["sizes"]))
    print(kind_of(given["kind"]), kind_of("water"), kind_of(3))
    print([isinstance(v, (date, Kind)) for v in given.values()])
    parsed: Any = json.loads('{"at": "2024-01-02T03:04:00", "price": 1.5, "Point": [1, null, true]}')
    print(json.dumps(plain(parsed)))
    print([isinstance(v, datetime) for v in parsed.values()], isinstance(parsed, (Decimal, dict)))


if __name__ == "__main__":
    main()
