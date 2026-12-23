class Animal:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Dog(Animal):
    def __init__(self, name: str) -> None:
        super().__init__(name)

    def rename(self, name: str) -> None:
        super().__init__(name)


def main() -> None:
    print(Dog("rex").name)


if __name__ == "__main__":
    main()
