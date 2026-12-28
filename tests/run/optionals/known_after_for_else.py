def first_long(names: list[str | None]) -> str:
    found: str | None = None
    for name in names:
        if name is None:
            continue
        found = name
        if len(name) > 3:
            break
    else:
        return "none"
    return found.upper()


def settled(texts: list[str]) -> int | None:
    value: int | None = None
    for text in texts:
        try:
            value = int(text)
        except ValueError:
            if value is not None:
                break
            continue
        finally:
            print("tried", text, value)
        if value > 10:
            value = None
    else:
        return value if value is not None else -1
    return value * 2


def given_by_else(numbers: list[int]) -> int:
    best: int | None = None
    for n in numbers:
        if n > 5:
            best = n
            break
    else:
        best = -1
    return best + 1


def still_open(numbers: list[int | None]) -> int:
    last: int | None = 0
    for n in numbers:
        last = n
        if n is None:
            break
    else:
        last = 7
    return 100 if last is None else last


def main() -> None:
    print(first_long(["a", None, "word"]), first_long(["a", None]), first_long([]))
    print(settled(["1", "2"]), settled(["x", "3", "y"]), settled(["50"]), settled(["50", "z"]))
    print(given_by_else([1, 9]), given_by_else([1]))
    print(still_open([1, None]), still_open([1]))


if __name__ == "__main__":
    main()
