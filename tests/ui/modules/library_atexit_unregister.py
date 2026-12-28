import atexit
from collections.abc import Callable

from typethon import own


def handed() -> None:
    print("handed")


def later(function: own[Callable[[], None]]) -> None:
    atexit.register(function)


def nested() -> None:
    def handed() -> None:
        print("nested")

    atexit.unregister(handed)


def main() -> None:
    later(handed)
    nested()
    atexit.unregister(handed)


if __name__ == "__main__":
    main()
