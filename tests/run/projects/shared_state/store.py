from dataclasses import dataclass, field

from errors import Missing


@dataclass
class Entry:
    name: str
    tags: list[str] = field(default_factory=list)


entries: dict[int, Entry] = {}
counter: list[int] = [0]
log: list[str] = []


def add(name: str) -> int:
    global counter
    global entries
    global log
    counter[0] += 1
    entries[counter[0]] = Entry(name)
    log.append(f"added {name}")
    return counter[0]


def tag(key: int, text: str) -> None:
    global entries
    if key not in entries:
        raise Missing(key)
    entries[key].tags.append(text)


def shown() -> list[str]:
    return [f"{key}:{entry.name}:{','.join(entry.tags)}" for key, entry in entries.items()]
