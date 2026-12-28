from collections.abc import Callable
from functools import partial
from typing import Self

from typethon import inout


class Page:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def put(self: inout[Self], make: Callable[[], str]) -> None:
        self.lines.append(make())


class Base:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def show(self, text: str, width: int = 3) -> str:
        return f"{self.name}:{text:>{width}}|"

    def run(self) -> str:
        page = Page()
        shown = partial(self.show, "a")
        page.put(shown)
        return page.lines[0]


class Middle(Base):
    pass


class Child(Middle):
    def show(self, text: str, width: int = 6) -> str:
        return f"<{self.name}:{text:>{width}}>"


def main() -> None:
    print(Base("base").run())
    print(Child("child").run())
    both: list[Base] = [Base("one"), Middle("two"), Child("three")]
    for each in both:
        print(each.run())


if __name__ == "__main__":
    main()
