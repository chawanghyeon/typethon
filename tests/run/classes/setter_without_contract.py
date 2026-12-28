class Knob:
    def __init__(self) -> None:
        self.raw: int = 1

    @property
    def level(self) -> int:
        return self.raw

    @level.setter
    def level(self, value: int) -> None:
        print("set", value)
        self.raw = value


class Fine(Knob):
    pass


def main() -> None:
    k = Fine()
    k.level = 4
    k.level += 1
    print(k.level)


if __name__ == "__main__":
    main()
