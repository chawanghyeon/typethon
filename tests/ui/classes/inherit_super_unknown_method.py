class Animal:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Dog(Animal):
    def speak(self) -> str:
        return super().speak() + "!"


def main() -> None:
    print(Dog("rex").speak())


if __name__ == "__main__":
    main()
