from typing import Any


class Range:
    def __init__(self) -> None:
        self.low: float = 0.0
        self.high: float = 0.0


def main() -> None:
    data: Any = {"ends": [1.5, 2.25], "short": [1.5]}
    found = Range()
    found.low, found.high = data["ends"]
    print(found.low, found.high * 2.0)
    first, found.high = data["ends"]
    print(first, found.high)
    try:
        found.low, found.high = data["short"]
    except ValueError as e:
        print(e)
    print(found.low, found.high)


if __name__ == "__main__":
    main()
