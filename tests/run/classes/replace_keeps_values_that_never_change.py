from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from pathlib import Path


class Kind(Enum):
    DAY = "day"
    WEEK = "week"


@dataclass(frozen=True)
class Rule:
    start: date
    kind: Kind
    days: tuple[int, ...] = ()
    until: datetime | None = None
    names: tuple[str, str] = ("a", "b")
    price: Decimal | int = 0
    every: timedelta = timedelta(days=1)
    folder: Path = Path("x")
    tags: frozenset[str] = frozenset()


def main() -> None:
    rule = Rule(date(2024, 2, 29), Kind.WEEK, (1, 3), datetime(2025, 1, 1), price=Decimal("1.50"))
    later = replace(rule, start=date(2024, 3, 1))
    other = replace(later, days=(*later.days, 5), names=("é" * 40, "z"), tags=frozenset({"new"}))
    last = replace(other, kind=Kind.DAY)
    print(rule)
    print(later)
    print(other.days, other.names, last.names, last.tags, last.until, last.price, last.every, last.folder)
    print(rule == replace(rule, until=rule.until), rule == later)


if __name__ == "__main__":
    main()
