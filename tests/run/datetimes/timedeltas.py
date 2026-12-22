from datetime import timedelta


def make(days: int) -> str:
    try:
        return str(timedelta(days=days))
    except OverflowError as e:
        return f"OverflowError: {e}"


def divide(a: timedelta, b: timedelta) -> str:
    try:
        return str(a // b)
    except ZeroDivisionError as e:
        return f"ZeroDivisionError: {e}"


def main() -> None:
    t = timedelta(days=1, hours=2, minutes=3, seconds=4, microseconds=5)
    print(t, repr(t), t.total_seconds(), t.days, t.seconds, t.microseconds)
    print(t * 2, 2 * t, t / 2, t // 3, t % timedelta(hours=5), -t, abs(-t), +t)
    print(
        timedelta(hours=1.5),
        timedelta(seconds=0.5) * 3,
        timedelta(days=0.25),
        timedelta(milliseconds=1500),
        timedelta(weeks=1),
    )
    print(t / timedelta(hours=1), t // timedelta(hours=1), t * 1.5, t / 2.5, timedelta(microseconds=1) * 0.5)
    print(t > timedelta(days=1), t == timedelta(days=1, seconds=7384, microseconds=5), t != t, t <= timedelta(0))
    print(sorted([t, timedelta(0), timedelta(days=-1)]), max(t, timedelta(days=3)), min(t, timedelta(days=3)))
    print(
        timedelta(),
        repr(timedelta()),
        timedelta(days=-1, seconds=1),
        timedelta(seconds=-1),
        timedelta.min,
        timedelta.max,
    )
    print(timedelta.resolution, timedelta(microseconds=-1), timedelta(days=2) + timedelta(hours=1) - timedelta(days=3))
    print(make(999999999), make(1000000000), make(-999999999), make(-1000000000), divide(t, timedelta(0)))
    total = timedelta(0)
    for k in range(4):
        total += timedelta(minutes=k * 45)
    print(total, total == timedelta(hours=4, minutes=30), str(total).startswith("4"))


if __name__ == "__main__":
    main()
