import time
from time import gmtime, strptime, struct_time

FORMATS = [
    ("2024-02-29 13:04:05", "%Y-%m-%d %H:%M:%S"),
    ("Thu Feb 29 13:04:05 2024", "%c"),
    ("02/29/24", "%x"),
    ("13:04:05", "%X"),
    ("1 jan 99", "%d %b %y"),
    ("SEPTEMBER 9, 1968", "%B %d, %Y"),
    ("12:05 am", "%I:%M %p"),
    ("12:05PM", "%I:%M%p"),
    ("2023 366", "%Y %j"),
    ("2024 9 4", "%Y %U %w"),
    ("2024 0 1", "%Y %W %w"),
    ("2020-W53-7", "%G-W%V-%u"),
    ("2021 01 Mon", "%G %V %a"),
    ("12:00 +0130", "%H:%M %z"),
    ("12:00 -01:30:15.250", "%H:%M %z"),
    ("12:00 Z utc", "%H:%M %z %Z"),
    ("5.25 100%", "%S.%f 100%%"),
    ("61  Friday", "%S %A"),
    ("29 Feb", "%d %b"),
    (" 7", "%d"),
]
WRONG = [
    ("2024-13-01", "%Y-%m-%d"),
    ("2024-01-01x", "%Y-%m-%d"),
    ("2023-02-30", "%Y-%m-%d"),
    ("0000", "%Y"),
    ("x", "%Q"),
    ("x", "%"),
    ("2024 100", "%G %j"),
    ("2024", "%G"),
    ("10 Mon", "%V %a"),
    ("2024 10 Mon", "%Y %V %a"),
    ("12:00 -01:3015", "%H:%M %z"),
]


def shown(t: struct_time) -> str:
    return f"{t.tm_year} {t.tm_mon} {t.tm_mday} {t.tm_hour}:{t.tm_min}:{t.tm_sec} {t.tm_wday} {t.tm_yday} {t.tm_isdst}"


def fields() -> None:
    t = gmtime(1709211845)
    print(t)
    print(shown(t), t.tm_gmtoff)
    print(t[0], t[-1], len(t), list(t), tuple(t)[:3], sum(t[i] for i in range(3)))
    print(t == gmtime(1709211845.75), t != gmtime(0), gmtime(0) < t, gmtime(-1).tm_year, gmtime(-0.5).tm_sec)
    made = struct_time((2024, 2, 29, 13, 4, 5, 3, 60, 0))
    print(made == t, made.tm_zone, made.tm_gmtoff)
    try:
        print(t[9])  # type: ignore
    except IndexError as e:
        print(e)
    try:
        struct_time((1, 2, 3))
    except TypeError as e:
        print(e)


def texts() -> None:
    t = gmtime(1709211845)
    print(time.asctime(t), "|", time.asctime((1999, 1, 2, 3, 4, 5, 6, 7, -1)))
    print(time.strftime("%Y-%m-%d %H:%M:%S %a %A %b %B %j %U %W %p %y %%", t))
    print(time.strftime("", t) == "", time.strftime("%H", (2000, 1, 1, 23, 0, 0, 0, 1, 0)))
    print(time.ctime(0) == time.asctime(time.localtime(0)), len(time.ctime()), len(time.asctime()))
    print(len(time.strftime("%Y")), len(time.strftime("%Y", time.localtime())))


def seconds() -> None:
    for n in (0, 86400 * 200, 1709211845):
        print(time.mktime(time.localtime(n)))
    print(time.mktime((2024, 14, 35, 0, 0, 0, 0, 0, -1)) == time.mktime((2025, 3, 7, 0, 0, 0, 0, 0, -1)))
    time.tzset()
    print(time.localtime(0).tm_gmtoff is None, time.gmtime(0).tm_gmtoff)


def refused() -> None:
    for t in [
        struct_time((2024, 13, 1, 0, 0, 0, 0, 1, 0)),
        struct_time((2024, 1, 32, 0, 0, 0, 0, 1, 0)),
        struct_time((2024, 1, 1, 24, 0, 0, 0, 1, 0)),
        struct_time((2024, 1, 1, 0, 60, 0, 0, 1, 0)),
        struct_time((2024, 1, 1, 0, 0, 62, 0, 1, 0)),
        struct_time((2024, 1, 1, 0, 0, 0, -3, 1, 0)),
        struct_time((2024, 1, 1, 0, 0, 0, 0, 367, 0)),
    ]:
        try:
            print(time.strftime("%Y", t))
        except ValueError as e:
            print(e)
    try:
        print(gmtime(float("nan")))
    except ValueError as e:
        print(e)
    try:
        print(gmtime(1e30))
    except OverflowError as e:
        print(e)


def parsed() -> None:
    for text, form in FORMATS:
        t = strptime(text, form)
        print(shown(t), t.tm_gmtoff, t.tm_zone)
    print(strptime("Thu Jan  1 00:00:00 1970") == gmtime(0))
    for text, form in WRONG:
        try:
            print(strptime(text, form))
        except ValueError as e:
            print(e)


def main() -> None:
    fields()
    texts()
    seconds()
    refused()
    parsed()


if __name__ == "__main__":
    main()
