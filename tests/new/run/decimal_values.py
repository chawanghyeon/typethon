import copy
import decimal
import json
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, order=True)
class Price:
    amount: Decimal
    unit: str = "KRW"


def kind(value: Decimal | str | None) -> str:
    match value:
        case Decimal():
            return f"decimal {value}"
        case str():
            return "text"
        case None:
            return "none"


def main() -> None:
    prices = [Price(Decimal("2.50")), Price(Decimal("1.10"), "USD")]
    print(sorted(prices), max(prices).amount, {p.amount: p.unit for p in prices})
    print(kind(Decimal(3)), kind("a"), kind(None))
    print(sum((p.amount for p in prices), Decimal(0)), sum([p.amount for p in prices], Decimal(0)))
    table: dict[Decimal, int] = {Decimal("1.0"): 1}
    print(table[Decimal(1)], Decimal("1.0") in table, Decimal(1) in [Decimal(1)], {Decimal(1), Decimal("1.00")})
    print(divmod(7, Decimal(2)), 7 % Decimal(4), 7 // Decimal(2), 1 / Decimal(4), 5 - Decimal(1), bool(Decimal(0)))
    total = Decimal(0)
    for n in range(4):
        total += n
        total *= 2
    print(total, -total, +total, abs(-total), decimal.Decimal("1e3"), copy.deepcopy(total), total is None)
    print(json.dumps({"a": float(Decimal("1.5")), "b": str(Decimal("1.50"))}))
    print(f"{total!r:>20}|{total!s:>8}|{total:08.2f}", "%s %.2f %d" % (total, total, total), "{:.1f}".format(Decimal("2.25")))
    print(min(Decimal(2), Decimal(1), Decimal(3)), str(Decimal("1E+3")), int("12") + Decimal("0.5"))
    print(Decimal("-1.23"), Decimal.from_float(0.5), Decimal(1) if total > 3 and not total == 5 else 0)


if __name__ == "__main__":
    main()
