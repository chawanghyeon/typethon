from __future__ import annotations

from collections import OrderedDict
from dataclasses import astuple, dataclass, field
from enum import Flag, IntEnum, StrEnum, auto


class Perm(Flag):
    READ = auto()
    WRITE = auto()
    RUN = auto()
    ALL = READ | WRITE | RUN


class Level(IntEnum):
    LOW = 1
    HIGH = 5


class Kind(StrEnum):
    FILE = "file"
    LINK = "link"


@dataclass(frozen=True, order=True)
class Entry:
    name: str
    size: int
    kind: Kind = Kind.FILE
    tags: tuple[str, ...] = ()


@dataclass
class Folder:
    entries: list[Entry] = field(default_factory=list)
    perms: dict[Perm, int] = field(default_factory=dict)
    level: Level = Level.LOW


class BadEntry(ValueError):
    pass


def check(entry: Entry, limit: int) -> None:
    if entry.size > limit:
        error = BadEntry(f"{entry.name} is {entry.size}")
        error.add_note(f"limit {limit}")
        raise error


def uniq(words: list[str]) -> list[str]:
    return list(dict.fromkeys(words))


def main() -> None:
    f = Folder(
        [Entry("a", 3), Entry("b", 9, Kind.LINK, ("x", "y"))], {Perm.READ: 1, Perm.READ | Perm.RUN: 2}, Level.HIGH
    )
    print(f)
    print(astuple(f))
    for e in f.entries:
        try:
            check(e, 5)
            print("ok", e.name)
        except BadEntry as err:
            print(err, err.__notes__)
    print(sorted(f.entries, reverse=True), max(f.entries, key=lambda e: e), min(f.entries, key=lambda e: -e.size).name)
    print(f.perms[Perm.RUN | Perm.READ], Perm.WRITE in f.perms, [p.name for p in Perm.ALL], Perm(0), bool(Perm(0)))
    print(~Perm.READ, Perm.ALL ^ Perm.RUN, Perm.READ in Perm.ALL, Perm.RUN, Perm(5))
    words = ["b", "a", "b", "c", "a", "d"]
    print(uniq(words), " ".join(dict.fromkeys(words)), len(dict.fromkeys(words)), "c" in dict.fromkeys(words))
    print([*dict.fromkeys(words)], dict(zip(dict.fromkeys(words), range(9), strict=False)), dict.fromkeys("abca", 0))
    for i, w in enumerate(dict.fromkeys(words), 1):
        print(i, w, end=";")
    print()
    od = OrderedDict((w, 1) for w in words)
    print(od, Level.HIGH > 2, Kind("link").upper(), f"{Kind.FILE:>6}|{Level.HIGH:03d}|{Perm.READ}")
    try:
        Perm(9)
    except ValueError as err:
        print(type(err).__name__)
    try:
        Kind("dir")
    except ValueError as err:
        print(err)


if __name__ == "__main__":
    main()
