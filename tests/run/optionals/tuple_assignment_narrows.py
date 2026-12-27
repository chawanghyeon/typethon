def window(items: list[int], lo: int | None = None, hi: int = 2) -> list[int]:
    if lo is None:
        lo, hi = 0, len(items)
    return items[lo:hi]


def label(first: str | None, last: str | None) -> str:
    size, first, last = 3, "ann", first
    if last is None:
        return first.upper() * size
    return first + last


def main() -> None:
    xs = [1, 2, 3, 4]
    print(window(xs), window(xs, 1), window(xs, 1, 4))
    print(label(None, "x"), label("bob", None))
    found = None
    for x in xs:
        if x > 2:
            found, left = x, 0
            print(found + 1, left)
    print(found)


if __name__ == "__main__":
    main()
