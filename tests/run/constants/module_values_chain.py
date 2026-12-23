class Counter:
    def __init__(self, start: int) -> None:
        self.start: int = start

    def next_after(self, n: int) -> int:
        return self.start + n


def make(base: int) -> list[int]:
    return [base, base + 1, base + 2]


def lookup(key: str) -> int:
    return LENGTHS[key]


BASE: list[int] = make(10)
LAST = BASE[2]
WORDS = ["alpha", "beta", "gamma"]
LENGTHS = {w: len(w) for w in WORDS}
UPPER = [w.upper() for w in WORDS]
JOINED = ",".join(UPPER)
SHORT = [w for w in WORDS if LENGTHS[w] < 5]
COUNTER = Counter(LAST)
PAIRS = [(w, LENGTHS[w]) for w in WORDS]
OFFSET = lookup("beta")


def main() -> None:
    print(BASE, LAST, WORDS, LENGTHS, UPPER, JOINED, SHORT)
    print(COUNTER.next_after(OFFSET), PAIRS)
    for w, n in PAIRS:
        print(w, n, lookup(w))
    for w in WORDS:
        print(w, LENGTHS[w])


if __name__ == "__main__":
    main()
