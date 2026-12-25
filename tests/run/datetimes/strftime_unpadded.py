import time
from datetime import UTC, date, datetime


def stamped(at: datetime, layouts: list[str]) -> list[str]:
    return [at.strftime(layout) for layout in layouts]


def main() -> None:
    morning = datetime(2024, 3, 5, 0, 7, 9, 45)
    evening = datetime(2025, 11, 30, 23, 48, 59, tzinfo=UTC)
    for at in [morning, evening]:
        print(at.strftime("%-d %B %Y, %-I:%M %p"))
        print(at.strftime("%-m/%-d/%y %-H:%-M:%-S day %-j"))
        print(f"{at:%b %-d} {at:%-I%p}", stamped(at, ["%-d", "%%-d", "%-d%-m", "%d-%m"]))
        print(at.time().strftime("%-H:%M %-I %p"))
    new_year = date(2024, 1, 2)
    print(new_year.strftime("%A, %B %-d"), new_year.strftime("%-m.%-d."), date(1999, 12, 31).strftime("%-y"))
    print(date(2005, 1, 1).strftime("%-y") == time.strftime("%-y", (2005, 1, 1, 0, 0, 0, 5, 1, 0)))
    print(time.strftime("%-d.%-m. %-H:%-M:%-S %-I %-j", (2024, 2, 3, 4, 5, 6, 5, 34, 0)))


if __name__ == "__main__":
    main()
