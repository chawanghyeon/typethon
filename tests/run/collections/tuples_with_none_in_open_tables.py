from typethon import inout

LEDGER: list[tuple[str | None, int]] = []


def walk(names: list[str]) -> list[tuple[str, int | None]]:
    found = []
    for i, name in enumerate(names):
        if not name:
            found.append((name, None))
            continue
        size = len(name) + i
        found.append((name, size))
    best = {}
    for name, n in found:
        best[name] = (n, None) if n is not None else (None, name)
    for k, (held, other) in best.items():
        print(repr(k), held, repr(other))
    return found


def later_none(count: int) -> int:
    marks = []
    marks.append((count, "a", None))
    marks.append((count + 1, None, 2.5))
    marks.append((count + 2, "c", 3.5))
    print(marks)
    return sum(1 for _, text, _ in marks if text is None)


def note(ledger: inout[list[tuple[str | None, int]]], amount: int) -> None:
    ledger.append((None, amount))


def main() -> None:
    print(walk(["a", "", "ccc"]))
    print(later_none(4))
    global LEDGER
    note(LEDGER, 3)
    print(LEDGER)


if __name__ == "__main__":
    main()
