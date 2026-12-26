from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def given_lines(path: str) -> list[tuple[str, bytes]]:
    found: list[tuple[str, bytes]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            kind, _, data = line.rstrip("\n").partition(" ")
            found.append((kind, bytes.fromhex(data)))
    return found


def told(kind: str, read: Callable[[T], str], given: T) -> None:
    try:
        print(kind, read(given))
    except Exception as e:
        print(kind, type(e).__name__, ascii(str(e)))
