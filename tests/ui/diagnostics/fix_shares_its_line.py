LOG: list[str] = []


class Buffer:
    def __init__(self) -> None:
        self.rows: list[str] = []

    def add(self, row: str) -> None:
        self.rows.append(row)

    def flush(self) -> str:
        old = self.rows; self.rows = []
        return ",".join(old) + f" ({len(self.rows)} left)"


def half(n: int) -> float: n /= 2; return n


def note(first: str,
         second: str) -> None: LOG.append(first + second)


def last(names: dict[str, str]) -> str:
    print("last"); return names.get("last").upper()


def main() -> None:
    b = Buffer()
    b.add("a")
    b.add("b")
    print(b.flush(), b.flush())
    size = 7
    print(half(size), half(4), size)
    note("a", "b")
    note("c", "d")
    print(LOG)
    print(last({"last": "z"}))


if __name__ == "__main__":
    main()
