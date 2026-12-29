from collections.abc import Iterator


def first(pairs: list[tuple[str, str]], key: str, default: str | None) -> str | None:
    return next((value for name, value in pairs if name == key), default)


def numbers() -> Iterator[int]:
    yield 1


def main() -> None:
    print(first([("a", "1")], "a", None), first([("a", "1")], "b", "z"), first([], "q", None))
    it = numbers()
    spare = 7 if first([], "q", "ab") == "ab" else None
    print(next(it, spare), next(it, spare))


if __name__ == "__main__":
    main()
