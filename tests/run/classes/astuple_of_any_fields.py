from dataclasses import astuple, dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum, Flag


class Kind(Enum):
    A = 1


class Need(Flag):
    X = 1


@dataclass
class Fee:
    amount: Decimal
    due: date


@dataclass
class Player:
    name: str
    fee: Fee
    fees: list[Fee] = field(default_factory=list)
    marks: tuple[int, ...] = ()
    spare: Fee | None = None
    by_name: dict[str, list[Fee]] = field(default_factory=dict)
    pair: tuple[Fee, int] | None = None
    kind: Kind | None = Kind.A
    need: Need = Need.X
    seen: set[int] = field(default_factory=set)
    grid: "list[list[int]]" = field(default_factory=list)


@dataclass
class Row:
    a: int
    b: str
    held: list[int]


def main() -> None:
    fee = Fee(Decimal(1), date(2024, 2, 2))
    print(astuple(fee))
    p = Player("ann", fee, [Fee(Decimal(2), date(2024, 2, 3))], (1, 2))
    print(astuple(p))
    q = Player("bo", Fee(Decimal(3), date.min), spare=Fee(Decimal(4), date.max), grid=[[1], [2, 3]], seen={3})
    q.by_name["x"] = [Fee(Decimal(5), date.min)]
    q.pair = (Fee(Decimal(6), date.min), 7)
    print(astuple(q))
    row = Row(1, "b", [2])
    a, b, held = astuple(row)
    held.append(3)
    print(a, b, held, row, astuple(row)[2], (*astuple(row)[:2],))


if __name__ == "__main__":
    main()
