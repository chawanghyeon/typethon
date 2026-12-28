from typing import Self

from typethon import inout


class Log:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.parts: list[str] = []

    def write(self: inout[Self], s: str) -> int:
        self.parts.append(s)
        return len(s)

    def __str__(self) -> str:
        return f"{self.name} of {len(self.parts)} parts"


class Limit:
    def __init__(self, most: int) -> None:
        self.most: int = most

    def __str__(self) -> str:
        if self.most > 2:
            raise ValueError(f"over {self.most}")
        return f"limit {self.most}"


def raised(limit: inout[Limit]) -> int:
    limit.most += 1
    return limit.most


def opened(limit: inout[Limit], name: str) -> Log:
    return Log(f"{name} {raised(limit)}")


def shown(log: inout[Log], most: int) -> None:
    limit = Limit(most)
    try:
        print("made", Limit(most), "end", file=log)
    except ValueError as e:
        print("failed", e, log.parts)
    try:
        print("named", limit, "end", file=log)
    except ValueError as e:
        print("failed", e, log.parts)


def main() -> None:
    log = Log("log")
    print("a", log, "b", log, file=log)
    print(log.parts)
    other = Log("other")
    shown(other, 1)
    shown(other, 3)
    limit = Limit(0)
    print(limit, raised(limit), limit, file=other)
    print(other.parts[-6:])
    print("before", limit, file=opened(limit, "first"))
    print(limit)
    n = 1
    print(n, (n := 5), n, file=other)
    print(other.parts[-6:])


if __name__ == "__main__":
    main()
