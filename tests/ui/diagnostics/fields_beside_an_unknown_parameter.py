from dataclasses import dataclass


@dataclass
class Point:
    x: int


class Rule:
    def __init__(self, name: str, size: int, note: str | None, limit: int | None, better=None) -> None:
        if limit is None:
            limit = 3
        self.name = name
        self.big = size > 3
        self.rows = [size]
        self.empty = []
        self.note = note
        self.limit = limit
        self.count = 0
        self.last = None
        self.at = Point(size)
        self.text = f"{name}!"
        self.better = better

    def shown(self) -> str:
        self.count += 1
        self.last = self.name
        return self.name


def main() -> None:
    print(Rule("a", 1, None, None).shown())


if __name__ == "__main__":
    main()
