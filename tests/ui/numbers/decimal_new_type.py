from decimal import Decimal
from typing import NewType

Price = NewType("Price", Decimal)


def main() -> None:
    print(Price(Decimal("1")))


if __name__ == "__main__":
    main()
