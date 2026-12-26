from collections.abc import Iterator

from support.c_calls import calls

from typethon.libraries.entries import Entry
from typethon.libraries.registry import LIBRARIES


def entry_tables() -> Iterator[tuple[str, Entry]]:
    for library in LIBRARIES.known:
        for key, derived in library.derived.items():
            held = getattr(derived.emit, "args", ())
            if held and isinstance(held[0], Entry):
                yield key, held[0]


def entry_calls() -> Iterator[tuple[str, Entry, str, list[str]]]:
    for key, entry in entry_tables():
        for text in [entry.c] if isinstance(entry.c, str) else entry.c.values():
            yield from ((key, entry, name, given) for name, given in calls(text))
