from datetime import datetime, timedelta


class Event:
    def __init__(self, at: datetime, name: str) -> None:
        self.at: datetime = at
        self.name: str = name


def hours(delta):
    return delta.total_seconds() / 3600


def later(at, by):
    return at + by


def alerts(events: list[Event], now: datetime):
    found = []
    quiet = hours(now - events[-1].at)
    if quiet > 48:
        found.append(f"quiet for {quiet:.1f} h")
    return found


def main() -> None:
    now = datetime(2024, 1, 9)
    print(alerts([Event(datetime(2024, 1, 1), "a")], now), later(now, timedelta(hours=1)))


if __name__ == "__main__":
    main()
