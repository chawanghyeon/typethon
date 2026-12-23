from __future__ import annotations

from enum import Enum


def show(kind: Kind = Kind.NULL) -> None:
    print(kind.name)


class Kind(Enum):
    NULL = 0
    TEXT = 1


def main() -> None:
    show()


if __name__ == "__main__":
    main()
