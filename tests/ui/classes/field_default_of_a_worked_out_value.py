from dataclasses import dataclass, field
from decimal import Decimal
from typing import ClassVar


@dataclass
class A:
    TAX: ClassVar[Decimal] = Decimal("0.07")
    tax: Decimal = TAX
    held: list[int] = field(default_factory=list)
    kept: list[int] = held


def main() -> None:
    print(A().tax)


if __name__ == "__main__":
    main()
