from dataclasses import asdict, dataclass, field, fields, replace
from datetime import date
from decimal import Decimal
from typing import ClassVar


@dataclass
class Fee:
    TAX: ClassVar[Decimal] = Decimal("0.07")
    KINDS: ClassVar[dict[str, int]] = {"a": 1}
    count: ClassVar[int] = 0
    price: Decimal
    made: date = date(2026, 1, 2)
    tags: list[str] = field(default_factory=list)

    def whole(self) -> Decimal:
        return self.price * (1 + self.TAX)

    def rank(self) -> int:
        Fee.count += 1
        return self.KINDS.get("a", 0) + self.count


@dataclass(kw_only=True, frozen=True)
class High:
    LIMIT: ClassVar[Decimal] = Decimal(5)
    HALF = LIMIT / 2
    n: int


def main() -> None:
    f = Fee(Decimal(10))
    print(f, f.whole(), Fee.TAX, f.rank(), f.rank(), Fee.count, [x.name for x in fields(f)])
    print(replace(f, price=Decimal(2), tags=["q"]).whole(), asdict(f))
    print(High(n=2), High.LIMIT, High.HALF, High(n=1).HALF)


if __name__ == "__main__":
    main()
