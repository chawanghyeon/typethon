from typing import Generic, TypeVar

T = TypeVar("T")


class Tagged(Generic[T]):
    def __init__(self, item: T, **marks: int) -> None:
        self.item: T = item
        self.marks: dict[str, int] = marks


def shown(given: dict[str, int]) -> None:
    try:
        print(Tagged("a", x=1, **given).marks)
    except TypeError:
        print("given twice")


if __name__ == "__main__":
    given = {"x": 2}
    shown(given)
    shown({"y": 3})
    print(Tagged(4, **given).marks, given)
