import json
from abc import ABC, abstractmethod
from typing import Any, ClassVar


class Shape(ABC):
    count: ClassVar[int] = 0

    def __init__(self, name: str) -> None:
        self.name: str = name
        Shape.count += 1

    @abstractmethod
    def area(self) -> float: ...

    def __str__(self) -> str:
        return f"{type(self).__name__} {self.name} {self.area():.1f}"


class Sq(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("sq")
        self.side: float = side

    def area(self) -> float:
        return self.side**2


def main() -> None:
    print(Sq(2.0), Shape.count)
    data: Any = json.loads("[1]")
    print(data)


if __name__ == "__main__":
    main()
