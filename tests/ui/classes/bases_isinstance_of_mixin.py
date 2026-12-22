class Animal:
    def speak(self) -> str:
        return "..."


class Loud:
    def shout(self) -> str:
        return "!"


class Dog(Animal, Loud):
    pass


class Cat(Animal):
    pass


def check(a: Animal) -> bool:
    return isinstance(a, Loud)


def main() -> None:
    print(check(Dog()), check(Cat()))


if __name__ == "__main__":
    main()
