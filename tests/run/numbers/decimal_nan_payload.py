from decimal import Decimal, InvalidOperation, getcontext


def main() -> None:
    long = Decimal("NaN12345")
    print(long, long + 1, -long, abs(long))
    wide = Decimal("NaN" + "1234567890" * 4)
    print(wide, wide + 1, wide * 2)
    getcontext().prec = 3
    print(long + 1, long * 2, Decimal(1) - long, long / 2, long // 2, long % 2, long**2)
    print(-long, abs(Decimal("-NaN12345")), +long)
    print(long.sqrt(), long.normalize(), long.quantize(Decimal("0.1")), long.to_integral_value())
    print(Decimal("NaN100") + 1, Decimal("NaN1000") + 1, long)
    print(getcontext().create_decimal("NaN123"))
    try:
        print(getcontext().create_decimal(long))
    except InvalidOperation as e:
        print(e)
    getcontext().prec = 9
    print(wide + 1, long + 1, Decimal("NaN1000000001") + 1)


if __name__ == "__main__":
    main()
