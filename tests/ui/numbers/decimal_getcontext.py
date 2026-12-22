from decimal import Decimal, getcontext


def main() -> None:
    getcontext().prec = 10
    print(Decimal("1") / Decimal("3"))


if __name__ == "__main__":
    main()
