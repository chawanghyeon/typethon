class Money:
    def __init__(self, cents: int) -> None:
        self.cents: int = cents

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            raise TypeError("only money is compared")
        return self.cents == other.cents


def money(cents: int) -> Money:
    return Money(cents)
