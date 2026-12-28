class Note:
    def __init__(self, text: str) -> None:
        self.text = text


def listed(notes: dict[str, Note]) -> list[str]:
    out: list[str] = []
    for name, note in sorted([(name, note) for name, note in notes.items()]):
        out.append(f"{name}={note.text}")
    return out


def by_name(notes: dict[str, Note]) -> list[str]:
    return [name for name, _ in sorted((notes.items()))]


def last_first(notes: dict[str, Note]) -> list[str]:
    pairs = sorted(
        notes.items(),
        reverse=True,  # é, the last (one)
    )
    return [name for name, _ in pairs]


def total(prices: list[float]) -> float:
    return sum((prices))


def main() -> None:
    notes = {"pear": Note("ripe"), "apple": Note("red"), "fig": Note("dry")}
    print(listed(notes), by_name(notes), last_first(notes))
    print(total([0.5, 1.25]))


if __name__ == "__main__":
    main()
