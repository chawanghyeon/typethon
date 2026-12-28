from datetime import date, datetime, time

FORMS = ["%C", "%g", "%k", "%l", "%r", "[%k:%M|%l|%C%y|%g-W%V]"]


def main() -> None:
    moments = [datetime(2024, 1, 5, 7, 8, 9), datetime(2021, 1, 1, 0, 0), datetime(1999, 12, 31, 23, 59, 59)]
    for moment in [*moments, datetime(2008, 12, 29, 12, 5, 6)]:
        print([moment.strftime(form) for form in FORMS])
    print(date(2024, 12, 30).strftime("%g %C"), time(15, 4, 5).strftime("%r|%l|%k"))


if __name__ == "__main__":
    main()
