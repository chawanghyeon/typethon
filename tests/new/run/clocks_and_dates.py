import time
from time import gmtime, mktime, strptime, tzname


def timed(n: int) -> float:
    start = time.perf_counter()
    time.sleep(0.01)
    return (time.perf_counter() - start) * n


def main() -> None:
    print(0.01 <= timed(1) < 1.0, time.time() > 1.7e9, time.time_ns() // 10**9 - int(time.time()) in (0, 1))
    print(time.monotonic() <= time.monotonic(), time.process_time() > 0, time.perf_counter_ns() > 0)
    print(time.timezone - time.altzone in (0, 1800, 3600), time.daylight in (0, 1), tzname[0] == time.tzname[0])
    t = gmtime(86400 * 365 * 30)
    year, month, *rest = t
    print(year, month, rest, t.tm_zone, t[-2], t <= t, t > gmtime(0))
    print(time.strftime("%Y-%m-%d %H:%M:%S %Z %z é", t))
    here = time.localtime(1234567890)
    print(time.strftime("%Z", here) == here.tm_zone, time.ctime(1e9) == time.asctime(time.localtime(1e9)))
    print(time.asctime(gmtime(1e9)), mktime(here), mktime((2024, 1, 1, 0, 0, 0, 0, 0, -1)) > 1.7e9)
    for wrong in (-1, float("nan")):
        try:
            time.sleep(wrong)
        except ValueError as e:
            print(e)
    forms = [
        ("2024-05-06T07:08:09+09:00", "%Y-%m-%dT%H:%M:%S%z"),
        ("12/31/99 11:59:59 PM", "%x %I:%M:%S %p"),
        ("UTC 5", "%Z %H"),
        ("2023 366", "%Y %j"),
        ("2020 10 7", "%G %V %u"),
        ("2024 0 Sunday", "%Y %W %A"),
    ]
    for text, form in forms:
        got = strptime(text, form)
        print(got, got.tm_gmtoff, got.tm_zone)


if __name__ == "__main__":
    main()
