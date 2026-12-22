from abc import ABC, abstractmethod


class Shape(ABC):
    @abstractmethod
    def area(self) -> float: ...

    @abstractmethod
    def name(self) -> str: ...


class Half(Shape):
    def area(self) -> float:
        return 1.0


def main() -> None:
    print(Shape())
    print(Half().area())


if __name__ == "__main__":
    main()
