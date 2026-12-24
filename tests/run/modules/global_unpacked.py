import tempfile
from pathlib import Path

low = 0
high = 10
rows: list[str] = []
seen: set[int] = set()
last = ""
at = 0


def bounds(xs: list[int]) -> tuple[int, int]:
    return min(xs), max(xs)


def scan(xs: list[int]) -> None:
    global low, high, at
    low, high = bounds(xs)
    for at in xs:
        if at > 3:
            break
    (low, other), high = (low + 1, 5), high * 2
    print(other)


def clear() -> None:
    global rows, seen, last
    rows, seen = ["a"], {1}
    rows.append("b")
    first, *rows = ["x", "y", "z"]
    for i, last in enumerate(rows):
        print(i, last, first)


def main() -> None:
    scan([4, 1, 7])
    print(low, high, at)
    clear()
    print(rows, seen, last)
    with tempfile.TemporaryDirectory() as d:
        print(Path(d).exists())


if __name__ == "__main__":
    main()
