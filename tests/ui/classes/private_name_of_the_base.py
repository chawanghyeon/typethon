class Account:
    def __init__(self, start: int) -> None:
        self.__total: int = start

    def balance(self) -> int:
        return self.__total


class Savings(Account):
    def doubled(self) -> int:
        return self.__total * 2


def main() -> None:
    s = Savings(100)
    print(s.balance(), s.doubled())


if __name__ == "__main__":
    main()
