class Money:
    def __init__(self, cents: int, label: str) -> None:
        self.cents: int = cents
        self.label: str = label

    def __truediv__(self, parts: int) -> "Money":
        return Money(self.cents // parts, self.label + "/" + str(parts))

    def __floordiv__(self, other: "Money") -> int:
        return self.cents // other.cents

    def __mod__(self, other: "Money") -> "Money":
        return Money(self.cents % other.cents, self.label)

    def __pow__(self, times: int) -> "Money":
        return Money(self.cents**times, self.label + "^")

    def __radd__(self, other: int) -> "Money":
        return Money(self.cents + other, "r" + self.label)

    def __rmul__(self, k: int) -> "Money":
        return Money(self.cents * k, str(k) + "*" + self.label)

    def __abs__(self) -> "Money":
        return Money(abs(self.cents), self.label)

    def __int__(self) -> int:
        return self.cents

    def __float__(self) -> float:
        return self.cents / 100

    def __le__(self, other: "Money") -> bool:
        return self.cents <= other.cents

    def __gt__(self, other: "Money") -> bool:
        return self.cents > other.cents

    def __ge__(self, other: "Money") -> bool:
        return self.cents >= other.cents

    def __lt__(self, other: "Money") -> bool:
        return self.cents < other.cents

    def __repr__(self) -> str:
        return f"Money({self.cents}, {self.label!r})"


def main() -> None:
    a, b = Money(1000, "a"), Money(300, "b")
    print(a / 4, a // b, a % b, b**2)
    print(5 + a, 3 * b, abs(Money(-7, "n")))
    print(int(a), float(b), a <= b, a >= b, a > b, a < b)
    items = [a, b, Money(500, "c")]
    items.sort()
    print(items)


if __name__ == "__main__":
    main()
