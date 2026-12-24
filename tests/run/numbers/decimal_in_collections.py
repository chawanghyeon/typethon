from decimal import Decimal
from uuid import UUID, uuid4


def main() -> None:
    prices = [Decimal("1.10"), Decimal("2.20"), Decimal("1.10")]
    print(prices, sum(prices, Decimal(0)), max(prices), min(prices))
    start = Decimal("0.05")
    print(sum((p * 2 for p in prices), start), sum((p for p in prices if p > 99), Decimal(0)), start)
    print(Decimal("1.10") in prices, Decimal(3) in prices, prices.index(Decimal("2.20")), prices.count(Decimal("1.10")))
    seen = {Decimal("1.0"): "a", Decimal("1.00"): "b"}
    print(seen, len(seen))
    print(sorted(prices), {Decimal(2), Decimal("2.0"), Decimal(3)} == {Decimal(2), Decimal(3)})
    ids = [UUID("12345678-1234-5678-1234-567812345678"), UUID(int_text())]
    print(ids, ids[0] < ids[1], sorted(ids, reverse=True) == [ids[1], ids[0]])
    names = {ids[0]: "first"}
    print(names[UUID("12345678123456781234567812345678")], UUID("12345678-1234-5678-1234-567812345678") in names)
    u = uuid4()
    print(uuid4() != u, len(str(u)), u.hex == str(u).replace("-", ""))


def int_text() -> str:
    return "ffffffff-ffff-ffff-ffff-ffffffffffff"


if __name__ == "__main__":
    main()
