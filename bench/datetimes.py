from datetime import datetime, timedelta


def make_stamps(n: int, seed: int) -> list[str]:
    start = datetime(2020, 1, 1)
    stamps: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        when = start + timedelta(minutes=seed % 2000000, seconds=seed // 64 % 60)
        stamps.append(when.isoformat())
    return stamps


def due_date(when: datetime) -> datetime:
    due = when + timedelta(days=when.day % 5 + 1, hours=8)
    weekday = due.weekday()
    if weekday >= 5:
        due += timedelta(days=7 - weekday)
    return due


def main() -> None:
    n_stamps = 6000
    stamps = make_stamps(n_stamps, 11)
    by_weekday = [0] * 7
    gap_seconds = 0
    previous = datetime(2020, 1, 1)
    last_label = ""
    for stamp in stamps:
        due = due_date(datetime.fromisoformat(stamp))
        by_weekday[due.weekday()] += 1
        gap = due - previous
        gap_seconds += abs(gap.days * 86400 + gap.seconds)
        previous = due
        label = due.strftime("%a %d %b %Y %H:%M")
        if label > last_label:
            last_label = label
    print(by_weekday, gap_seconds)
    print(previous.isoformat(), last_label)


if __name__ == "__main__":
    main()
