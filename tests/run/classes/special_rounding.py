import math


class Money:
    def __init__(self, cents: int) -> None:
        self.cents: int = cents

    def __round__(self, ndigits: int = 0) -> "Money":
        step = 10 ** (2 - ndigits)
        return Money((self.cents + step // 2) // step * step)

    def __floor__(self) -> int:
        return self.cents // 100

    def __ceil__(self) -> int:
        return -(-self.cents // 100)

    def __trunc__(self) -> int:
        return self.cents // 100 if self.cents >= 0 else -(-self.cents // 100)

    def __divmod__(self, count: int) -> "tuple[Money, Money]":
        return Money(self.cents // count), Money(self.cents % count)

    def __str__(self) -> str:
        return f"{self.cents / 100:.2f}"


def main() -> None:
    price = Money(1999)
    print(round(price), round(price, 1))
    print(math.floor(price), math.ceil(price), math.trunc(price), math.trunc(Money(-250)))
    each, left = divmod(price, 3)
    print(each, left, divmod(17, 5), round(2.675, 2), math.floor(-0.5))


if __name__ == "__main__":
    main()
