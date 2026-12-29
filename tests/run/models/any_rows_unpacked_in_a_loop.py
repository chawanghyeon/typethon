import json
from collections.abc import Iterator
from typing import Any


def rows() -> Iterator[Any]:
    yield json.loads('[1, "x"]')
    yield json.loads('[2, "y"]')
    yield json.loads('[3, "z"]')


def short() -> Iterator[Any]:
    yield json.loads("[1]")


def table() -> dict[str, int]:
    found: dict[str, int] = {}
    for a, b in rows():
        found[b] = a
    return found


def main() -> None:
    for a, b in rows():
        if a == 3:
            break
        print(a, b)
    print([b for _, b in rows() if b != "x"], table())
    print({str(b): a for a, b in rows()})
    try:
        for a, b in short():
            print(a, b)
    except ValueError as e:
        print("ValueError", e)


if __name__ == "__main__":
    main()
