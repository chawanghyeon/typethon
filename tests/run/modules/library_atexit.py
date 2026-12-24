import atexit
import os
import sys
import tempfile
from atexit import register

EVENTS: list[str] = []


class Journal:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.lines: list[str] = []

    def close(self) -> None:
        print("close", self.name, len(self.lines))


JOURNAL = Journal("module")


def note(text: str, count: int = 1, *, end: str = "!") -> int:
    print("note", text * count + end)
    return count


def last() -> None:
    print("last", EVENTS)


def never() -> None:
    print("never printed")


def registers_more() -> None:
    print("registered inside a helper", len(EVENTS))


@atexit.register
def decorated() -> None:
    print("decorated", len(EVENTS))


@register
def decorated_by_name() -> None:
    global EVENTS
    EVENTS.append("decorated by name")
    print("decorated by name")


def keep(word: str) -> None:
    atexit.register(note, word, 2)


def remove(path: str) -> None:
    os.remove(path)
    print("removed", os.path.exists(path))


def main() -> None:
    global EVENTS
    register(last)
    register(never)
    atexit.register(note, "plain")
    atexit.register(note, "keyword", end="?")
    count = 2
    atexit.register(note, "sum" + "med", count + 1, end="." * count)
    atexit.register(print, "printed", 1, 2.5, sep="-")
    atexit.register(lambda: print("a lambda", len(EVENTS)))
    atexit.register(JOURNAL.close)
    local = Journal("local")
    local.lines.append("first")
    atexit.register(local.close)
    for word in ("one", "two"):
        keep(word)
    path = os.path.join(tempfile.gettempdir(), f"typethon-atexit-{os.getpid()}")
    with open(path, "w", encoding="utf-8") as fp:
        fp.write("x")
    atexit.register(remove, path)

    def nested() -> None:
        print("nested", count)

    atexit.register(nested)
    atexit.register(registers_more)
    atexit.unregister(never)
    atexit.unregister(never)
    EVENTS.append("main")
    print("end of main")
    sys.exit(0)


if __name__ == "__main__":
    main()
