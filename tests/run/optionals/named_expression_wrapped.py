from abc import ABC, abstractmethod


class Animal(ABC):
    @abstractmethod
    def sound(self) -> str: ...


class Dog(Animal):
    def sound(self) -> str:
        return "woof"


class Bad(Exception):
    def __init__(self, name: str, value: str | None = None) -> None:
        self.name: str = name
        self.value: str | None = value


def show(value: str | None) -> None:
    print("none" if value is None else value)


def count(value: int | None) -> None:
    print(value)


def either(value: list[int] | str) -> None:
    print(value)


def heard(animal: Animal | None) -> None:
    print("silence" if animal is None else animal.sound())


def main() -> None:
    word = "ab"
    show(kept := f"{word}!")
    print(kept)
    count(n := len(word))
    print(n)
    either(xs := [n, 2])
    print(xs)
    heard(dog := Dog())
    print(dog.sound())
    try:
        raise Bad("x", f"no {word}")
    except Bad as err:
        print(err.name, err.value, err)


if __name__ == "__main__":
    main()
