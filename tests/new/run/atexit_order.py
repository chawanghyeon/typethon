import atexit
import sys
from atexit import register

EVENTS: list[str] = []


class Journal:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.lines: list[str] = []

    def close(self) -> None:
        print("close", self.name, len(self.lines))


class Ending:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("gone", self.name)


JOURNAL = Journal("module")
ENDING = Ending("with the module")


def note(text: str, count: int = 1, *, end: str = "!") -> int:
    print("note", text * count + end)
    return count


def last() -> None:
    print("last", EVENTS)
    atexit.register(note, "from the last")


def fails() -> None:
    raise ValueError("ignored")


def keep(word: str) -> None:
    atexit.register(note, word, 2)


atexit.register(print, "first registered", 1)


def main() -> None:
    global EVENTS
    register(last)
    atexit.register(note, "plain")
    atexit.register(note, "keyword", end="?")
    count = 2
    atexit.register(note, "sum" + "med", count + 1, end="." * count)
    atexit.register(lambda: print("a lambda", len(EVENTS)))
    atexit.register(lambda: JOURNAL.close())
    atexit.register(fails)
    for word in ("one", "two"):
        keep(word)
    EVENTS.append("main")
    print("end of main")
    sys.exit(3)


if __name__ == "__main__":
    main()
