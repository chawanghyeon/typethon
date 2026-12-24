import sys
from enum import IntEnum


class Status(IntEnum):
    OK = 0
    BAD = 3


def checked(n: int) -> Status:
    return Status.BAD if n > 2 else Status.OK


def found(n: int) -> int | None:
    return None if n > 2 else n


def leave(kind: int) -> None:
    if kind == 0:
        sys.exit(checked(kind))
    if kind == 1:
        sys.exit(kind > 0)
    if kind == 2:
        sys.exit(found(kind))
    if kind == 3:
        sys.exit(found(kind))
    if kind == 4:
        sys.exit(None)


def main() -> None:
    for kind in range(5):
        try:
            leave(kind)
        except SystemExit as e:
            print(kind, e.code == 0, e.code == 1, e.code == 2, e.code is None)
    sys.exit(checked(0))


if __name__ == "__main__":
    main()
