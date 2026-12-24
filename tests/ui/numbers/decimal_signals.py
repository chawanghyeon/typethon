from decimal import Decimal, Inexact


def main() -> None:
    print(Inexact)
    print(Decimal("1") / Decimal("3"))


if __name__ == "__main__":
    main()
