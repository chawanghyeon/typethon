class Box:
    def __init__(self) -> None:
        self._names: list[str] = []

    @property
    def names(self) -> list[str]:
        return self._names

    @names.setter
    def names(self, value: list[str]) -> None:
        self._names = value

    @property
    def first(self) -> Missing:
        return self._names[0]

    @first.setter
    def first(self, value: str) -> None:
        self._names[0] = value


def main() -> None:
    box = Box()
    box.names = ["a"]
    print(box.names)


if __name__ == "__main__":
    main()
