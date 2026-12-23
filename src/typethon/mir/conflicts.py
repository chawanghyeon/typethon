from enum import Enum

from typethon.diagnostics.errors import Fix, Note, help_only
from typethon.middle.types import Kind
from typethon.mir.body import Await, Statement, Terminator, Yield


class Access(Enum):
    READ = "read"
    SHARED = "shared borrow"
    RESERVE = "reserved inout borrow"
    MUT = "inout borrow"
    ACTIVATE = "inout argument"
    WRITE = "write"
    MOVE = "move"


READS = (Access.READ, Access.SHARED, Access.RESERVE)
CHANGES = (Access.RESERVE, Access.MUT, Access.WRITE)


def copied_first(name: str) -> Fix:
    return help_only(f"copy what it needs of `{name}` into a local first")


def effect_conflict(name: str, stmt: Statement | Terminator, act: str) -> tuple[str, tuple[Note, ...], Fix]:
    copied = copied_first(name)
    if isinstance(stmt, Await):
        return f"`{name}` is borrowed across this `await`, where another task can change it", (), copied
    if isinstance(stmt, Yield):
        return f"`{name}` is borrowed across this `yield`, where the caller can change it", (), copied
    return f"{act} the module-level `{name}` while it is still borrowed here", (), copied


HELD = {
    Kind.LOOP: "cannot {verb} `{root}` while `{name}` still refers to one of its items after the loop",
    Kind.UPDATE: "cannot {verb} `{root}` while `{text}` waits for the value of its augmented assignment",
    Kind.INDEXED: "cannot {verb} `{root}` while its item `{text}` waits for an index",
    Kind.BORROW: "cannot {verb} `{root}` while `{name}` borrows it",
    Kind.VIEW: "cannot {verb} `{root}` while the list `{name}` still holds items borrowed from it",
    Kind.GATHER: "cannot {verb} `{root}` while the list `{name}` gathers items borrowed from it",
    Kind.RETURN: "cannot {verb} `{root}` while `{text}` still holds items borrowed from it",
    Kind.TEMP: "cannot {verb} `{root}` while `{text}` still holds items borrowed from it",
}
HELD_BORROWING = (Kind.RETURN, Kind.TEMP)


def loop_conflict(kind: Access, root: str) -> str:
    if kind is Access.MOVE:
        return f"cannot move `{root}` while looping over it"
    if kind in READS:
        return f"cannot use `{root}` while a loop changes its elements"
    return f"cannot change `{root}` while looping over it"
