from datetime import date


def read(year: int, week: int, day: int) -> None:
    try:
        print(date.fromisocalendar(year, week, day))
    except ValueError as e:
        print(year, week, day, e)


def main() -> None:
    read(2020, 53, 7)
    read(2020, 53, 9)
    read(2023, 53, 1)
    read(2023, 53, 9)
    read(2023, 54, 0)


if __name__ == "__main__":
    main()
