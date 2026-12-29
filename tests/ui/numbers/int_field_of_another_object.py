class Egg:
    def __init__(self, tag: str) -> None:
        self.tag = tag
        self.stress = 0


class Incubator:
    def __init__(self, room: int) -> None:
        self.temperature = room
        self.eggs = [Egg("a"), Egg("b")]

    def warm(self, power):
        self.temperature += power * 0.5
        for egg in self.eggs:
            egg.stress += abs(self.temperature - 37.5)


def show(temperature):
    return f"{temperature:.2f}"


def main() -> None:
    box = Incubator(30)
    box.warm(3)
    print(show(box.temperature))
    for egg in box.eggs:
        print(egg.tag, f"{egg.stress:.2f}")


if __name__ == "__main__":
    main()
