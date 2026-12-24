from collections.abc import Callable


def size(text: str) -> int:
    return len(text)


def given(text: str) -> None:
    return size(text)


def either(text: str) -> None:
    return None if text else size(text)


def lent(names: list[str], items: list[list[str]]) -> None:
    if names:
        return names
    return items[0]


def each(action: Callable[[int], None]) -> None:
    action(1)


def main() -> None:
    each(lambda n: n + 1)
    lent([], [["a"]])
    given("a")
    either("b")


if __name__ == "__main__":
    main()
