import enum
import string
from enum import Enum
from html.parser import HTMLParser
from typing import Any, Generic, NamedTuple, TypeVar

T = TypeVar("T")

class Color(Enum):
    RED = [1]
    BLUE = [2]

class Kind(enum.Enum):
    A = "a"

class Row(NamedTuple):
    a: int = 1

class Box(Generic[T]):
    made: list[int] = []

    def __init__(self, x: T) -> None:
        self.x: T = x
        self.made.append(1)

class Tags(HTMLParser):
    store: dict[str, Any] = {}

    def note(self, name: str) -> None:
        self.store[name] = [name]
        self.show(self.store)

    def show(self, data: Any) -> None:
        print(data)

class Text(string.Template):
    seen: list[str] = []

    def see(self) -> None:
        self.seen.append(self.template)

def main() -> None:
    print(Color.RED, Kind.A, Row())
    Box("a")
    Box(1)
    print(Box.made)
    tags = Tags()
    tags.note("a")
    Tags().note("b")
    print(Tags.store)
    Text("$a").see()
    Text("$b").see()
    print(Text.seen)

if __name__ == "__main__":
    main()
