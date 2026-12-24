def parts(text: str) -> tuple[int | str, ...]:
    return tuple(part.lower() if not part.isdigit() else int(part) for part in text.split("."))


def found(text: str | None) -> tuple[int | str, ...] | None:
    if text is None:
        return None
    return tuple(int(part) if part.isdigit() else part for part in text.split("."))


def shown(items: set[int | str]) -> str:
    return ",".join(sorted(f"{item}" for item in items))


def optional(xs: list[int]) -> list[int | None]:
    return [x if x > 1 else None for x in xs]


def main() -> None:
    print(parts("abc.1.Twelve"), found("A.2"), found(None))
    print(shown(set(int(c) if c.isdigit() else c for c in "a1b2")))
    print(shown({int(c) if c.isdigit() else c for c in "z9"}))
    print(shown(set([1, "a"])), shown(set([1, 2])))
    numbers = [3, 4]
    print(shown(set(numbers)))
    frozen: frozenset[int | str] = frozenset(int(c) if c.isdigit() else c for c in "77")
    print(frozen, 7 in numbers)
    maybe: list[int | None] | None = [x if x > 3 else None for x in numbers]
    print(maybe, optional([1, 2]), list(x if x != 3 else None for x in numbers))
    table: dict[str, int | str] | None = {str(x): x if x > 3 else "small" for x in numbers}
    print(table)
    either: int | tuple[int | None, ...] = tuple(x if x > 3 else None for x in numbers)
    print(either)
    empty: set[int] = set([])
    print(len(empty))


if __name__ == "__main__":
    main()
