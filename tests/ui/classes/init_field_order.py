import time


class Parser:
    def __init__(self, url: str = "") -> None:
        self.entries: list[str] = []
        self.set_url(url)
        self.checked: float = 0.0  # never read yet
        self.depth: int = 1

    def set_url(self, url: str) -> None:
        self.entries.append(url)


class Counter:
    def __init__(self, first: int) -> None:
        self.step: int = 1
        self.reset(first)
        self.count: int = first

    def reset(self, value: int) -> None:
        self.count = value * 2


class Clock:
    def __init__(self) -> None:
        self.ticks: int = 0
        self.tick()
        self.started: float = time.time()

    def tick(self) -> None:
        self.ticks += 1


def main() -> None:
    parser = Parser("a")
    print(parser.entries, parser.checked, parser.depth)
    print(Counter(3).count, Clock().ticks)


if __name__ == "__main__":
    main()
