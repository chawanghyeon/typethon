import abc
import collections.abc
import dataclasses
import decimal
import enum
import typing as t
import uuid
import zoneinfo
from datetime import date as date_type
from datetime import datetime as dt


class Color(enum.Enum):
    RED = enum.auto()
    BLUE = enum.auto()


class Shape(abc.ABC):
    @abc.abstractmethod
    def area(self) -> int: ...


@dataclasses.dataclass
class Square(Shape):
    side: int
    date: date_type
    tags: list[str] = dataclasses.field(default_factory=list)

    def area(self) -> int:
        return self.side * self.side


def show(x: int | None, rows: collections.abc.Iterable[int]) -> t.Literal["none", "some"]:
    uuid = sum(rows)
    print(x, uuid)
    return "none" if x is None else "some"


def main() -> None:
    s = Square(3, date_type(2024, 1, 2))
    print(s, s.area(), s.date.year)
    print(decimal.Decimal("1.5") + 1, uuid.UUID("00000000-0000-0000-0000-000000000005").hex, Color.BLUE)
    print(zoneinfo.ZoneInfo("Asia/Seoul"), dt(2024, 1, 2, 3).isoformat())
    print(show(None, [1, 2]), show(3, (4, 5)))


if __name__ == "__main__":
    main()
