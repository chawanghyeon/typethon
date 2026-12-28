from typing import Self

from typethon import inout


class Report:
    def __init__(self, rows: list[int]) -> None:
        self.rows: list[int] = rows

    def limit(self: inout[Self]) -> int:
        try:
            return self.most
        except AttributeError:
            self.most = 10
            print("limit set for", len(self.rows))
            return self.most


class Page:
    title: str | None

    def __init__(self, number: int) -> None:
        self.number: int = number

    def shown(self: inout[Self]) -> str:
        try:
            return f"{self.title}"
        except Exception:
            self.title = f"page {self.number}"
            return "untitled"


def main() -> None:
    report = Report([1, 2, 3])
    print(report.limit(), report.limit())
    page = Page(3)
    print(page.shown(), page.shown())


if __name__ == "__main__":
    main()
