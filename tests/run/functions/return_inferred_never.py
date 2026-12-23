import sys
from typing import NoReturn


def fail(message: str) -> NoReturn:
    print(message)
    sys.exit(4)


def refuse(message: str) -> NoReturn:
    fail("refused " + message)


def load(name: str | None) -> int:
    if name is None:
        refuse("no name")
    return len(name)


def main() -> None:
    print(load("ab"))
    try:
        print(load(None))
    except SystemExit as e:
        print("exit", e)


if __name__ == "__main__":
    main()
