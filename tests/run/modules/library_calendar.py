import calendar
import time
from calendar import isleap, leapdays, monthcalendar, monthrange, weekday


def seconds() -> None:
    for at in (0, 951782400, 1709211845, -86400 * 400):
        print(calendar.timegm(time.gmtime(at)))


def main() -> None:
    seconds()
    print([isleap(y) for y in (1900, 1904, 2000, 2023, 2024, 2100)])
    print(leapdays(2000, 2025), leapdays(1900, 1901), leapdays(2024, 2024), leapdays(1, 10000))
    print(weekday(2024, 2, 29), weekday(2000, 1, 1), weekday(1, 1, 1), weekday(9999, 12, 31), weekday(10000, 1, 1))
    print(weekday(0, 3, 1), weekday(-5, 7, 4), calendar.weekday(2025, 1, 6))
    for year, month in ((2024, 2), (2023, 2), (2025, 1), (2025, 12), (1900, 2)):
        first, count = monthrange(year, month)
        print(int(first), count)
    for week in monthcalendar(2024, 2):
        print(week)
    print(monthcalendar(2026, 2), calendar.monthcalendar(2021, 8)[-1])
    print(calendar.day_name[0], calendar.day_abbr[6], calendar.month_name[12], calendar.month_abbr[1])
    print(calendar.MONDAY, calendar.SUNDAY, len(calendar.month_name), calendar.month_name[0] == "")
    for month in (0, 13):
        try:
            print(monthrange(2024, month))
        except ValueError as e:
            print(e)
    for month, day in ((13, 1), (2, 30), (0, 1), (4, 0)):
        try:
            print(weekday(2024, month, day))
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
