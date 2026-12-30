from typethon import own


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("guard", self.name, [guard.name for guard in GUARDS])


class Entry:
    def __init__(self, number: int) -> None:
        self.number: int = number

    def __del__(self) -> None:
        print("entry", self.number, len(NAMED))


class Part:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("part", self.name, HOLDER is None)


class Holder:
    def __init__(self, part: own[Part]) -> None:
        self.part: Part = part


class Root:
    def __init__(self, items: own[list[str]]) -> None:
        self.items: list[str] = items

    def __del__(self) -> None:
        print("root", 0 if ROOT is None else len(ROOT.items))


class Reader:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("reader", self.name, len(WRITERS))


class Writer:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("writer", self.name, len(READERS))


ROOT: Root | None = None
HOLDER: Holder | None = None
READERS: list[Reader] = []
WRITERS: list[Writer] = []
NAMED: dict[str, Entry] = {}
GUARDS: list[Guard] = []


def main() -> None:
    global ROOT, HOLDER, READERS, WRITERS, NAMED, GUARDS
    ROOT = Root(["pen"])
    HOLDER = Holder(Part("door"))
    READERS = [Reader("r")]
    WRITERS = [Writer("w")]
    NAMED = {"x": Entry(1)}
    GUARDS = [Guard("a"), Guard("b")]
    print("end", len(GUARDS))


if __name__ == "__main__":
    main()
