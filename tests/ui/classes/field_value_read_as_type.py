from dataclasses import dataclass
from datetime import date


def newest(entries: list[Entry]) -> str:
    return max(entry.name for entry in entries)


@dataclass
class Entry:
    name: str
    date: date | None = None


@dataclass
class Trip:
    date: str = "today"
    size: int = 2

    def until(self, day: date | None) -> str:
        return self.date if day is None else str(day)


@dataclass
class Plan:
    date: date = date(2024, 3, 1)

    def beside(self, days: list[date]) -> int:
        return len(days)


@dataclass
class Shelf:
    date: int | date | None = None


def main() -> None:
    print(newest([Entry("a"), Entry("b", date(2024, 3, 1))]))
    print(Trip().until(None), Trip().until(date(2024, 3, 1)))
    print(Plan().beside([date(2024, 3, 2)]), Shelf().date is None)


if __name__ == "__main__":
    main()
