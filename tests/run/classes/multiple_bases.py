from abc import ABC, abstractmethod
from dataclasses import dataclass


class Animal:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def speak(self) -> str:
        return self.name + " makes a sound"

    def kind(self) -> str:
        return "animal"


class Loud:
    def shout(self, text: str) -> str:
        return text.upper() + "!"

    def kind(self) -> str:
        return "loud"


class Tagged:
    def tags(self) -> list[str]:
        return ["tagged"]

    def label(self) -> str:
        return "tagged"


class Dog(Animal, Loud, Tagged):
    def speak(self) -> str:
        return self.shout(super().speak())

    def label(self) -> str:
        return "dog/" + super().label()


class Root:
    def trace(self) -> str:
        return "root"


class Left(Root):
    def trace(self) -> str:
        return "left>" + super().trace()


class Right(Root):
    def trace(self) -> str:
        return "right>" + super().trace()

    def only_right(self) -> str:
        return "right only"


class Both(Left, Right):
    def trace(self) -> str:
        return "both>" + super().trace()


class Plain(Left, Right):
    pass


class Shape(ABC):
    @abstractmethod
    def area(self) -> float: ...

    def describe(self) -> str:
        return f"area {self.area()}"


class Named:
    def title(self) -> str:
        return "named"


class Square(Named, Shape):
    def __init__(self, side: float) -> None:
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


class Describable(ABC):
    @abstractmethod
    def caption(self) -> str: ...

    def describe_me(self) -> str:
        return "I am " + self.caption()


class Cat(Animal, Describable):
    def caption(self) -> str:
        return "cat " + self.name


@dataclass
class Id:
    ident: int


@dataclass
class Label:
    text: str


@dataclass
class Item(Id, Label):
    price: int = 0

    def summary(self) -> str:
        return f"{self.ident}:{self.text}:{self.price}"


def main() -> None:
    dog = Dog("rex")
    print(dog.speak(), dog.kind(), dog.shout("hi"), dog.tags(), dog.label(), dog.name)
    print(Both().trace(), Plain().trace(), Both().only_right())
    square = Square(3.0)
    print(square.describe(), square.title(), square.area())
    item = Item("pen", 7, 3)
    print(item.summary(), item, Item("x", 1).summary())
    print(Item("x", 1) == Item("x", 1), Item("x", 1) == Item("y", 1))
    cat = Cat("tom")
    print(cat.describe_me(), cat.speak(), cat.kind())
    animals = [Dog("a"), Dog("b")]
    print([a.speak() for a in animals])


if __name__ == "__main__":
    main()
