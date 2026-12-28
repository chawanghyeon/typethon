class Door:
    def __init__(self, names: list[str], share: int) -> None:
        self.show("opened")
        self.first: str = names[0]
        self.part: int = 12 // share
        self.wide: int = share + 1

    def show(self, what: str) -> None:
        print("door", what, type(self).__name__)


def main() -> None:
    door = Door(["ann"], 3)
    print(door.first, door.part, door.wide)


if __name__ == "__main__":
    main()
