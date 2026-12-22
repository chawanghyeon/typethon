import re
from dataclasses import dataclass

LINE = re.compile(r"(?P<name>\w+):\s*(?P<count>\d+)")
TOKEN = r"[A-Za-z]+|\d+|\S"


@dataclass
class Entry:
    name: str
    count: int


def parse(text: str) -> list[Entry]:
    found: list[Entry] = []
    for line in text.split("\n"):
        m = LINE.fullmatch(line)
        if m is not None:
            name = m.group("name")
            count = m.group("count")
            if name is not None and count is not None:
                found.append(Entry(name, int(count)))
    return found


def words(text: str) -> list[str]:
    return re.findall(TOKEN, text)


def pairs(text: str) -> list[tuple[str, ...]]:
    return re.findall(r"(\w)(\d)", text)


def spans(text: str) -> list[tuple[int, int]]:
    return [m.span() for m in re.finditer(r"\w+", text)]


def first_two(text: str) -> list[str | None]:
    m = re.search(r"(\w)(\w)?", text)
    if m is None:
        return []
    return [m.group(1), m.group(2)]


def main() -> None:
    entries = parse("apple: 3\nbanana:12\nbad line\ncherry: x\nfig:  7")
    print(entries)
    for e in entries:
        print(e.name, e.count)
    text = "x1 y22 a5"
    kept = text
    print(words(kept), kept)
    print(pairs(text), spans(text))
    print(first_two("ab"), first_two("a"), first_two(""))
    owned = [m.group() for m in re.finditer(r"\d+", text)]
    owned.append("extra")
    print(owned)
    groups: dict[str, str | None] = {}
    m = LINE.match("key: 5")
    if m is not None:
        groups = m.groupdict()
    print(groups)
    pattern = re.compile(r"(\w+)\s(\w+)")
    print(pattern.findall("one two three four"), pattern.split("a b c d"))
    print(len(pattern.sub(r"\2 \1", "one two three four")))


if __name__ == "__main__":
    main()
