class Animal:
    def __init__(self, name: str) -> None:
        self.name = name


class Dog(Animal):
    def bark(self) -> str:
        return self.name + " barks"


def greet(a: Animal) -> str:
    return "hi " + a.name


def main() -> None:
    print(greet(Dog("rex")))


if __name__ == "__main__":
    main()
