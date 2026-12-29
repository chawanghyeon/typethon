from decimal import Decimal


def main() -> None:
    print(Decimal(), repr(Decimal()), Decimal() + 1, sum([Decimal("1.5")], Decimal()))


if __name__ == "__main__":
    main()
