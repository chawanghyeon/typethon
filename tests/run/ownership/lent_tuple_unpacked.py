class Rack:
    def __init__(self) -> None:
        self.slots: list[tuple[str, list[int]]] = [("low", [1, 2]), ("high", [3])]


def totals(items: list[tuple[str, list[int]]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i, (key, values) in enumerate(items):
        for value in values:
            out[key] = out.get(key, i) + value
    return out


def sizes(items: list[tuple[str, tuple[int, list[str]]]]) -> list[int]:
    found: list[int] = []
    for name, (count, words) in items:
        found.append(len(name) + count + len(words))
    for item in items:
        name, (count, words) = item
        found.append(len(words))
    return found


def main() -> None:
    items = [("a", [1]), ("b", [2, 3])]
    print(totals(items))
    print(sizes([("x", (2, ["p", "q"])), ("yy", (3, []))]))
    pair = items[1]
    key, values = pair
    print(key, values, pair)
    first, held = items[0]
    print(first, held)
    rack = Rack()
    name, slot = rack.slots[-1]
    print(name, slot)
    a, b = pair[0], pair[1]
    print(a, b, items)


if __name__ == "__main__":
    main()
