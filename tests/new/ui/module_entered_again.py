import numpy as np

ITEMS: list[str] = ["a", "b"]
NAME: str | None = "x"


def add(text: str) -> None:
    global ITEMS
    ITEMS.append(text)


def clear() -> None:
    global NAME
    NAME = None


def show() -> None:
    for x in ITEMS:
        print(x)


def each() -> None:
    for x in ITEMS:
        np.array(x)


def tested() -> int:
    if NAME is not None:
        n = np.array(1) + 1
        return len(NAME)
    return 0


def fine() -> None:
    for x in ITEMS.copy():
        print(x)
