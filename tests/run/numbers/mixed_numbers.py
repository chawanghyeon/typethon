def average(xs: list[int]) -> float:
    total = 0
    for x in xs:
        total += x
    return total / len(xs)


def main() -> None:
    price = 0.75
    qty = 3
    print(price * qty, qty * price, qty + 0.5, 1 - 0.25, 7 // 2.0, -5 // 2.0, 7 % 2.5, -7 % 2.5, 6 / 1.5)
    total = 0.0
    total += qty
    total -= 1
    total *= 2
    print(total, average([1, 2, 4]))
    print(qty < 3.5, 3.0 == qty, qty != 3.0, 2.5 > qty, qty >= 3.0, qty <= 2.9)
    big = 9007199254740993
    print(big > 9007199254740992.0, big == 9007199254740992.0, 9007199254740992.0 < big)
    print(9223372036854775807 < 9223372036854775808.0, -9223372036854775807 - 1 == -9223372036854775808.0)


if __name__ == "__main__":
    main()
