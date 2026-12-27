from decimal import Decimal


def main() -> None:
    top, low, none = Decimal("Infinity"), Decimal("-Infinity"), Decimal("NaN")
    print(f"[{top:010.2f}] [{low:010.2f}] [{none:08}] [{top:+010}] [{low:010.1%}] [{top:04}]")
    print(f"[{top:0=10}] [{low:0=10}] [{none:0>6}] [{low:=+12}] [{top:*^12}] [{low:<11}]")
    print(f"[{top:%}] [{low:.1%}] [{none: }] [{top:+,.2f}] [{Decimal('-NaN12'):09.1f}]")
    print(f"[{Decimal('-0'):06.1f}] [{Decimal('-12.5'):08}] [{Decimal(12):05}]")


if __name__ == "__main__":
    main()
