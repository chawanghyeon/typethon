from dataclasses import dataclass


@dataclass
class Pet:
    name: str


class Dog(Pet):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.tricks: int = 0


def main() -> None:
    pets: list[Pet] = [Pet("cat"), Dog("rex")]
    print(pets)


if __name__ == "__main__":
    main()
