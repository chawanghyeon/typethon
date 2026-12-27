from datetime import datetime


class Client:
    def __init__(self, name: str) -> None:
        self.name: str = name


def client_for(name: str) -> Client | None:
    return Client(name) if name else None


def missing(first: str) -> str:
    a = client_for(first)
    if a is None:
        return "none"
    if not (a and first):
        return "missing"
    return "found"


def shown(first: str) -> str:
    a = client_for(first)
    if a is None:
        return "none"
    if a and a.name == "x":
        return "x"
    return "other"


def named(first: str) -> str:
    a = client_for(first)
    if a is None:
        return "none"
    return a.name if a else "no name"


def latest(ends: list[datetime | None], start: datetime) -> list[datetime]:
    return [(end or start) for end in ends if end is not None]


def known(at: datetime, size: int) -> bool:
    return bool(at and size > 1)


def main() -> None:
    start = datetime(2024, 1, 2)
    print(missing("a"), shown("x"), shown("a"), named(""), named("n"))
    print(latest([None, datetime(2024, 5, 6)], start), known(start, 2))


if __name__ == "__main__":
    main()
