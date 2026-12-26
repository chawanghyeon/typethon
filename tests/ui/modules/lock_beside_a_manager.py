import threading


class Kept:
    _guard = threading.Lock()

    def __init__(self, path: str) -> None:
        self.path: str = path
        self._lock = threading.RLock()

    def write(self, text: str) -> int:
        with self._lock, open(self.path, "w") as f:
            f.write(text)
        with open(self.path) as f, self._lock:
            size = len(f.read())
        with (
            self._guard,
            open(self.path) as é,
            self._lock,
            open(self.path) as g,
        ):
            return size + len(é.read()) + len(g.read())


def main() -> None:
    first, second = Kept("/dev/null"), Kept("/dev/null")
    second._lock = first._lock
    print(first.write("a"), second.write("b"))


if __name__ == "__main__":
    main()
