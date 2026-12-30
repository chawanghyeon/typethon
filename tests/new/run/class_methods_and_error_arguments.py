class AppError(Exception):
    def __init__(self, code: int, text: str) -> None:
        super().__init__(text)
        self.code: int = code


class Quiet(Exception):
    def __init__(self, code: int, name: str = "x") -> None:
        self.code: int = code
        self.text: str = name


class Loud(Quiet):
    def __init__(self, text: str) -> None:
        super().__init__(len(text))
        self.more: str = text


class Maybe(KeyError):
    def __init__(self, key: str, count: int) -> None:
        if count == 0:
            super().__init__(key)
        elif count == 1:
            super().__init__(key, count)
        self.count: int = count


class Counter:
    def __init__(self) -> None:
        self.__n: int = 0

    def add(self) -> int:
        n = self.__n + 1
        return n


def show(e: Exception) -> None:
    print(repr(e), str(e))


class Money:
    TAGS: int = 3

    def __init__(self, cents: int) -> None:
        self.cents: int = cents

    @classmethod
    def of(cls, cents: int) -> "Money":
        print(cls.TAGS, cls.__name__)
        return cls(cents)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        return self.cents == other.cents


class Coin(Money):
    TAGS: int = 4


def main() -> None:
    show(AppError(1, "a"))
    show(Quiet(1))
    show(Quiet(1, "b"))
    show(Quiet(1, name="b"))
    show(Loud("abc"))
    show(Maybe("k", 0))
    show(Maybe("k", 1))
    show(Maybe("k", 2))
    print(Counter().add(), Money.of(3) == Money(3), Coin.of(2) != Money(3))
    try:
        raise Loud("zz")
    except Quiet as e:
        print(e, e.code, e.text)


if __name__ == "__main__":
    main()
