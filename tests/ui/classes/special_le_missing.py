class Money:
    def __init__(self, cents: int) -> None:
        self.cents: int = cents

    def __gt__(self, other: "Money") -> bool:
        return self.cents > other.cents


def main() -> None:
    print(Money(1) >= Money(2))


if __name__ == "__main__":
    main()
