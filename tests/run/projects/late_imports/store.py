from __future__ import annotations

from datetime import date, datetime


class Store:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def describe(self) -> str:
        from views import render

        return render(self.name)


def find(stores: list[Store], name: str) -> bool:
    return any(s.name == name for s in stores)


def day() -> datetime:
    today = date(2020, 1, 1)
    return datetime(today.year, today.month, today.day)


def main() -> None:
    print("store", day())
