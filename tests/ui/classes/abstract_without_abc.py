from abc import abstractmethod


class Shape:
    @abstractmethod
    def area(self) -> float: ...


def main() -> None:
    print(Shape().area())


if __name__ == "__main__":
    main()
