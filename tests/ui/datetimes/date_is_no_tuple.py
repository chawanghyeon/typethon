from datetime import date, timedelta


def main() -> None:
    a, b, c = timedelta(1)
    print(a, b, c)
    day = date(2026, 1, 1)
    print(day[:2])
    print(3 in day)
    for y, m, d in [day]:
        print(y, m, d)
    match day:
        case (y, m, d):
            print(y, m, d)
        case _:
            print("no")


if __name__ == "__main__":
    main()
