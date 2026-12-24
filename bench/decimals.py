from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def make_lines(n: int, seed: int) -> list[str]:
    lines: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        price = f"{seed % 900 + 10}.{seed // 7 % 100:02d}"
        quantity = f"{seed // 11 % 40 + 1}.{seed // 13 % 1000:03d}"
        rate = f"0.{seed // 17 % 2000 + 100:04d}"
        lines.append(f"{price};{quantity};{rate}")
    return lines


def to_cents(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def main() -> None:
    n_lines = 10000
    taxes: list[Decimal] = []
    net_total = Decimal("0.00")
    largest = Decimal("0.00")
    large_orders = 0
    limit = Decimal(10000)
    for line in make_lines(n_lines, 5):
        price, quantity, rate = line.split(";")
        net = to_cents(Decimal(price) * Decimal(quantity))
        tax = to_cents(net * Decimal(rate))
        net_total += net
        taxes.append(tax)
        if net > limit:
            large_orders += 1
        if net + tax > largest:
            largest = net + tax
    tax_total = sum(taxes, Decimal("0.00"))
    print(net_total, tax_total, net_total + tax_total)
    print(largest, large_orders)


if __name__ == "__main__":
    main()
