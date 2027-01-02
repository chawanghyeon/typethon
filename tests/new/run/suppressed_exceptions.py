import contextlib
import os
from contextlib import nullcontext, suppress


class Mine(Exception):
    pass


ERRORS = (KeyError, Mine)


def found(d: dict[str, int], key: str) -> int:
    with suppress(KeyError, IndexError):
        return d[key]
    return -1


def loops() -> None:
    for i in range(5):
        with suppress(ValueError):
            if i == 1:
                continue
            if i == 3:
                break
            if i == 2:
                raise ValueError(i)
            print("ran", i)
    print("after")


def main() -> None:
    with suppress(ValueError):
        int("x")
    print("end")
    with suppress():
        print("in")
    print(found({"a": 1}, "a"), found({"a": 1}, "b"))
    loops()
    with contextlib.suppress(FileNotFoundError):
        os.remove("/nowhere/at/all")
    with suppress(*ERRORS):
        raise Mine("x")
    with suppress(OSError), nullcontext(3) as three:
        print(three)
        open("/nowhere/at/all")
    try:
        with suppress(KeyError):
            int("y")
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    main()
