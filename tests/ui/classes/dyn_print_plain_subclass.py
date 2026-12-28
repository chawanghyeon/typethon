from dataclasses import dataclass


@dataclass
class Pet:
    name: str
    legs: int


class Dog(Pet):
    def __init__(self, name: str) -> None:
        self.legs: int = 4
        self.name: str = name


def main() -> None:
    pets: list[Pet] = [Pet("fish", 0), Dog("rex")]
    print(pets)


if __name__ == "__main__":
    main()
