class Fixed:
    @property
    def level(self) -> int:
        return 7


class Knob:
    def __init__(self) -> None:
        self.raw: int = 1

    @property
    def level(self) -> int:
        return self.raw

    @level.setter
    def level(self, value: int) -> None:
        self.raw = value


class Locked(Fixed, Knob):
    pass


class Open(Knob, Fixed):
    pass


def main() -> None:
    x = Locked()
    x.level = 5
    print(x.level, Open().level)


if __name__ == "__main__":
    main()
