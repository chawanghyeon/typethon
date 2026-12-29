from dataclasses import dataclass
from enum import IntEnum, StrEnum


class Color(StrEnum):
    RED = "red"


class Level(IntEnum):
    LOW = 1


@dataclass
class Row:
    cell: int | str
    note: str | None = None


def cells(c: Color, n: Level) -> dict[str, int | str]:
    return {"a": 1, "c": c, "n": n}


def either(c: Color) -> int | str:
    return c


def maybe(c: Color, wanted: bool) -> str | None:
    return c if wanted else None


def show(value: int | str) -> str:
    return f"{value + 1}" if isinstance(value, int) else value.upper()


def main() -> None:
    for name, cell in cells(Color.RED, Level.LOW).items():
        print(name, show(cell))
    print(show(either(Color.RED)), maybe(Color.RED, True), maybe(Color.RED, False))
    table: dict[str, int | str] = {}
    table["k"] = Color.RED
    table["n"] = Level.LOW
    print(table["k"], table["n"], show(Level.LOW))
    row = Row(Color.RED, Color.RED)
    row.note = Color.RED
    row.cell = Level.LOW
    print(show(row.cell), row.note)


if __name__ == "__main__":
    main()
