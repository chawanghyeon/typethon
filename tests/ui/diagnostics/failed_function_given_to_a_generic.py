from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def parsed(text: str) -> list[Missing]:
    return []


def show(parse: Callable[[str], T], text: str) -> T:
    return parse(text)


def main() -> None:
    show(parsed, "a")
    print(len(3))


if __name__ == "__main__":
    main()
