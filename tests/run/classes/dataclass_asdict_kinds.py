import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum, IntEnum, StrEnum
from pathlib import Path
from typing import NamedTuple
from uuid import UUID


class Kind(Enum):
    FIRE = "fire"
    WATER = "water"


class Level(IntEnum):
    LOW = 1
    HIGH = 2


class Mode(StrEnum):
    FAST = "fast"


class Color(str, Enum):  # noqa: UP042
    RED = "red"


class Spot(NamedTuple):
    x: int
    y: float


@dataclass
class Inner:
    kind: Kind
    pair: tuple[int, str]


@dataclass
class Writable:
    level: Level
    mode: Mode
    color: Color
    spot: Spot
    pair: tuple[int, str]
    sizes: tuple[int, ...]
    names: dict[int, str]


@dataclass
class Event:
    name: str
    kind: Kind
    day: date
    at: datetime
    wait: timedelta
    price: Decimal
    key: UUID
    path: Path
    inner: Inner
    kinds: list[Kind]
    other: Kind | None = None


def event() -> Event:
    return Event(
        "e",
        Kind.FIRE,
        date(2024, 1, 2),
        datetime(2024, 1, 2, 3, 4, 5),
        timedelta(minutes=5),
        Decimal("1.50"),
        UUID("12345678-1234-5678-1234-567812345678"),
        Path("a/b.txt"),
        Inner(Kind.WATER, (1, "p")),
        [Kind.FIRE, Kind.WATER],
    )


def kept() -> None:
    d = asdict(event())
    print(d)
    print(d["kind"], d["day"], d["at"], d["price"], d["key"], d["path"], d["inner"])
    kind: Kind = d["kind"]
    day: date = d["day"]
    at: datetime = d["at"]
    price: Decimal = d["price"]
    key: UUID = d["key"]
    print(kind is Kind.FIRE, day.year, at.hour, price * 2, key)
    print(json.dumps(d, default=str))
    print(json.dumps(asdict(event()), default=str, indent=2, sort_keys=True))


def refused() -> None:
    try:
        print(json.dumps(asdict(Inner(Kind.WATER, (1, "p")))))
    except TypeError as err:
        print(err)


def replaced() -> None:
    inner = Inner(Kind.WATER, (1, "p"))
    d = asdict(inner)
    d["kind"] = inner.kind.value
    print(d, json.dumps(d))


def writable() -> None:
    w = Writable(Level.HIGH, Mode.FAST, Color.RED, Spot(1, 2.5), (3, "q"), (4, 5, 6), {7: "seven", 1: "one"})
    d = asdict(w)
    print(d)
    print(json.dumps(d), json.dumps(d, sort_keys=True))
    print(d["spot"][0], len(d["sizes"]), d["names"][7], d["pair"][1])
    level: Level = d["level"]
    mode: Mode = d["mode"]
    print(level is Level.HIGH, mode is Mode.FAST, d["mode"], d["level"], d["color"])


def main() -> None:
    kept()
    refused()
    replaced()
    writable()


if __name__ == "__main__":
    main()
