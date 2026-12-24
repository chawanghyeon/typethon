from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field


@dataclass
class Item:
    name: str
    tags: list[str] = field(default_factory=list)


db: dict[int, Item] = {}
counter: list[int] = [0]
log: list[str] = []
names: set[str] = {"root"}


def next_id() -> int:
    global counter
    counter[0] += 1
    return counter[0]


def add(name: str) -> int:
    global db
    global names
    global log
    key = next_id()
    db[key] = Item(name)
    names.add(name)
    log.append(f"added {name}")
    return key


def tag(key: int, text: str) -> None:
    global db
    if key not in db:
        raise KeyError(key)
    db[key].tags.append(text)


def rename(key: int, name: str) -> str:
    global db
    old = db[key].name
    db[key].name = name
    return old


def shown() -> list[str]:
    return [f"{key}:{item.name}:{','.join(item.tags)}" for key, item in db.items()]


def lines() -> Iterator[str]:
    for i in range(len(log)):
        yield log[i]


def remove(key: int) -> None:
    global db
    global log
    del db[key]
    log.append(f"removed {key}")


def main() -> None:
    global db
    global log
    first = add("one")
    second = add("two")
    tag(first, "x")
    tag(first, "y")
    print(rename(second, "deux"), shown())
    try:
        tag(9, "z")
    except KeyError as e:
        print("missing", e)
    for line in lines():
        print(line)
    remove(first)
    print(shown(), sorted(names), counter)
    for item in db.values():
        item.tags.append("all")
    print(db[second].tags, len(log))
    log.clear()
    print(log, len(db))


if __name__ == "__main__":
    main()
