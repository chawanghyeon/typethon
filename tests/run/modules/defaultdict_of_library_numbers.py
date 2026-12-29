from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction


def by_day(rows: list[tuple[str, int, str]]) -> defaultdict[str, defaultdict[int, Decimal]]:
    out: defaultdict[str, defaultdict[int, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for name, day, amount in rows:
        out[name][day] += Decimal(amount)
    return out


def main() -> None:
    days = by_day([("a", 1, "2.50"), ("a", 1, "0.25"), ("b", 2, "7")])
    print({k: dict(v) for k, v in days.items()})
    start = defaultdict(lambda: Decimal("10.00"))
    start["k"] -= 3
    print(start["k"], start["new"], sorted(start.items()))
    totals: defaultdict[str, Decimal] = defaultdict(Decimal)
    totals["a"] += Decimal("1.5")
    totals["b"] += Decimal(2)
    print(dict(totals), totals["c"])
    spent = defaultdict(timedelta)
    spent["x"] += timedelta(minutes=5)
    print(spent, sum(spent.values(), timedelta()))
    parts: defaultdict[str, Fraction] = defaultdict(Fraction)
    parts["x"] += Fraction(1, 3)
    print(parts["x"], parts["y"])


if __name__ == "__main__":
    main()
