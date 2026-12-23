import asyncio
from collections.abc import Iterator
from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Person:
    name: str
    note: str | None
    tags: list[str]


def renamed(person: inout[Person]) -> list[str]:
    old = person.name
    kept: list[str] = []
    for tag in person.tags:
        tag = tag.upper()  # noqa: PLW2901
        kept.append(tag)
        person.name = tag + "!"
    now = person.name

    def again() -> str:
        return now + "?"

    person.name = "new"
    kept.append(again())
    note = person.note
    if note is not None:
        person.note = None
        kept.append(note)
    kept.append(old)
    return kept


def last_kept(words: inout[list[str]]) -> str:
    last = ""
    for word in words:
        last = word
    words.clear()
    return last


def added(numbers: list[int]) -> int:
    out = 0
    for n in numbers:
        n += 1  # noqa: PLW2901
        out += n
    return out


def swapped(table: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in table.items():
        key, value = value, key  # noqa: PLW2901
        out[key] = value
    return out


def repeated(table: dict[str, int]) -> Iterator[str]:
    for key, count in table.items():
        yield key * count


def grown(rows: own[list[tuple[str, int]]]) -> list[tuple[str, int]]:
    for name, size in list(rows):
        rows.append((name + "x", size + 1))
        rows[0] = (name, size)
    first = rows[0][0]
    rows[0] = ("gone", 0)
    print(first)
    return rows


async def waited(person: inout[Person]) -> str:
    name = person.name
    await asyncio.sleep(0)
    person.name = "later"
    return name


async def main() -> None:
    person = Person("one", "note", ["a", "b"])
    print(renamed(person), person)
    print(last_kept(["p", "q"]), added([1, 2, 3]))
    print(swapped({"k": "v"}), list(repeated({"q": 2, "r": 3})))
    print(grown([("m", 1), ("n", 2)]))
    print(await waited(person), person.name)


if __name__ == "__main__":
    asyncio.run(main())
