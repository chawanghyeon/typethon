from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

if sys.version_info >= (3, 11):
    from enum import StrEnum
else:
    from enum import Enum as StrEnum

if sys.platform == "win32":
    import msvcrt

    def clear() -> str:
        return "cls"
else:

    def clear() -> str:
        return "clear"

if sys.version_info < (3, 0):
    LIMIT = 1
else:
    LIMIT = 2


def each() -> Iterator[int]:
    yield 1


def main() -> None:
    print(list(each()), clear(), LIMIT)
    if TYPE_CHECKING:
        print("never")


if __name__ == "__main__":
    main()
