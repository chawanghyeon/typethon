from datetime import date
from enum import Enum
from typing import NewType


def label(user: UserId) -> str:
    return f"user {user}"


UserId = NewType("UserId", int)


class Token:
    class Kind(Enum):
        NUMBER = 1
        WORD = 2

    kind: Token.Kind

    def __init__(self, text: str) -> None:
        self.kind = Token.Kind.NUMBER if text.isdigit() else Token.Kind.WORD


class Shelf:
    def __init__(self) -> None:
        self.names: list[str] = ["b", "a"]

    def list(self) -> str:
        return ", ".join(self.names)

    def add(self, names: list[str]) -> None:
        self.names += names


class Visit:
    def __init__(self, year: int) -> None:
        self.year: int = year

    @property
    def date(self) -> str:
        return f"{self.year}-01-01"

    def days_until(self, day: date | None = None) -> int:
        return 0 if day is None else day.toordinal() - 738000


def main() -> None:
    print(label(UserId(3)), Token("12").kind.name, Token("ab").kind.name)
    shelf = Shelf()
    shelf.add(["c"])
    print(shelf.list())
    visit = Visit(2024)
    print(visit.date, visit.days_until(), visit.days_until(date(2024, 3, 1)))


if __name__ == "__main__":
    main()
