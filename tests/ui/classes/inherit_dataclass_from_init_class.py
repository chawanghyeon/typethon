from dataclasses import dataclass


class Animal:
    def __init__(self, name: str) -> None:
        self.name: str = name


@dataclass
class Dog(Animal):
    age: int


def main() -> None:
    print(Dog(3).age)


if __name__ == "__main__":
    main()
