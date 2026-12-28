import atexit
from collections.abc import Callable

from typethon import own


class Handle:
    def __init__(self, on_close: own[Callable[[], None]]) -> None:
        self.on_close: Callable[[], None] = on_close

    def __del__(self) -> None:
        self.on_close()


def closed() -> None:
    print("closed")


HANDLES = [Handle(closed)]


def report() -> None:
    print("kept", len(HANDLES))


def main() -> None:
    atexit.register(report)
    print("end")


if __name__ == "__main__":
    main()
