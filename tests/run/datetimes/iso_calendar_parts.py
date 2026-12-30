from datetime import date, datetime


def main() -> None:
    i = date(2026, 1, 1).isocalendar()
    print(i[1], i[0], i[-1], i[:2], datetime(2026, 12, 30).isocalendar()[1] + 1)
    y, w, _ = i
    print(y, w, [f"{d.isocalendar()[1]:02}" for d in [date(2026, 5, 1)]])
    for a, b, c in [i]:
        print(a, b, c)


if __name__ == "__main__":
    main()
