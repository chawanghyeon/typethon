from datetime import date, datetime


def main() -> None:
    print(date(2024, 1, 1) < datetime(2024, 1, 1))


if __name__ == "__main__":
    main()
