import os; import threading


class Counter:
    def __init__(self, start: int) -> None:
        self.lock = threading.Lock(); self.count = start
        self.steps = 0; self.held = threading.RLock()

    def add(self, amount: int) -> int:
        with self.lock:
            self.count += amount
        with self.held:
            self.steps += 1
        return self.count


def main() -> None:
    counter = Counter(5)
    print(counter.add(2), counter.add(3), os.sep)
    print(counter.count, counter.steps)


if __name__ == "__main__":
    main()
