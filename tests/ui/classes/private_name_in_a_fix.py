class Box:
    def __init__(self, limit: int | None) -> None:
        self.__limit: int | None = limit

    def room(self) -> int:
        return self.__limit + 1

    def __grow(self, by: int) -> None:
        self.__limit = by

    def widen(self, by: int) -> None:
        self.__grow(by)


def main() -> None:
    box = Box(3)
    print(box.room())
    box.widen(8)
    print(box.room())


if __name__ == "__main__":
    main()
