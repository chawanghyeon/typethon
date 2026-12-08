from dataclasses import dataclass

from typethon import own


@dataclass
class Item:
    name: str
    tag: tuple[str, int]
    note: str | None


def keep(s: str, out: own[list[str]]) -> list[str]:
    out.append(s)
    return out


def remember(s: own[str], seen: own[list[str]]) -> list[str]:
    seen.append(s)
    return seen


def first(items: list[Item]) -> str:
    return items[0].name


def main() -> None:
    words = ["banana", "Apple", "fig"]
    items = [Item("pen", ("a", 1), None), Item("ink", ("b", 2), "dry")]
    print([w for w in words], [(len(w), w) for w in words if "a" in w])
    print([i.name for i in items], [i.tag for i in items], [i.note for i in items])
    print(sorted(words, key=lambda w: (len(w), w)), min(items, key=lambda i: i.tag).name)
    s = "kept"
    t = s
    print(s, t, keep(s, []), remember(s, []), s)
    out: list[str] = []
    for w in words:
        out.append(s)
        out.append(w)
    print(out, first(items))
    names = [words[0], items[1].name]
    for k in {"x": 1, "y": 2}:
        names.append(k)
        names.append(k)
    print(names)
    note: str | None = "n"
    if note is not None:
        copied = note
        print(copied)
    print(note, words, items)


if __name__ == "__main__":
    main()
