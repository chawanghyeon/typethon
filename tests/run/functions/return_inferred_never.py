import sys


def fail(message: str):
    print(message)
    sys.exit(4)


def refuse(message: str):
    fail("refused " + message)


def load(name: str | None) -> int:
    if name is None:
        refuse("no name")
    return len(name)  # type: ignore


def main() -> None:
    print(load("ab"))
    try:
        print(load(None))
    except SystemExit as e:
        print("exit", e)


if __name__ == "__main__":
    main()
