LEDGER = []


def note(action: str, cents: int) -> None:
    LEDGER.append((len(LEDGER) + 1, action, cents))


def main() -> None:
    note("a", 1)
    note("b", 2)
    for line in LEDGER:
        print(line)


if __name__ == "__main__":
    main()
