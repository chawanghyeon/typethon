from datetime import timedelta
from decimal import Decimal


def maybe(n: int) -> timedelta | None:
    return timedelta(seconds=n) if n < 5 else None


def main() -> None:
    td = timedelta(0)
    if td:
        print("yes")
    if not timedelta(seconds=1):
        print("no")
    if not Decimal("0.00"):
        print("zero", bool(Decimal(3)), bool(td))
    for n in (0, 1, 9):
        found = maybe(n)
        print(n, "set" if found else "unset")
    print(td or timedelta(days=2), Decimal(0) or Decimal(7))
    price: Decimal | None = Decimal("0.0")
    if price:
        print("priced")


if __name__ == "__main__":
    main()
