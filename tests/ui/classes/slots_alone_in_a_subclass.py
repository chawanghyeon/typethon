class Animal:
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name: str = name


class Cat(Animal):
    __slots__ = ()


class Dog(Animal):
    __slots__ = ()

    def sound(self) -> str:
        return "woof"


def main() -> None:
    print(Cat("tom").name, Dog("rex").sound())


if __name__ == "__main__":
    main()
