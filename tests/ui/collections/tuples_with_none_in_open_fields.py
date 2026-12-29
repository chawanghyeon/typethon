LEDGER = []


class Queue:
    def __init__(self) -> None:
        self.timers = []
        self.seen = {}

    def add(self, name: str) -> None:
        self.timers.append((name, None))
        self.timers.append((name, 1.5))
        self.seen[name] = (None, 1)
        self.seen[name + "x"] = ("q", None)


def note(text: str, amount: int) -> None:
    LEDGER.append((text, None))
    LEDGER.append((None, amount))


def only_none() -> None:
    steps = []
    steps.append(("a", None))
    print(steps)


def main() -> None:
    q = Queue()
    q.add("n")
    note("t", 4)
    print(q.timers, q.seen, LEDGER)
    only_none()


if __name__ == "__main__":
    main()
