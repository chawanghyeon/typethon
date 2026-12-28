from typing import Self

from typethon import inout, own


class Entry:
    def __init__(self, text: str) -> None:
        self.text: str = text


class Journal:
    def __init__(self) -> None:
        self.entries: list[Entry] = []
        self.named: dict[str, Entry] = {}

    def append(self: inout[Self], entry: own[Entry]) -> None:
        self.entries.append(entry)

    def __setitem__(self: inout[Self], name: str, entry: own[Entry]) -> None:
        self.named[name.upper()] = entry

    def __getitem__(self, name: str) -> str:
        return self.named[name.upper()].text


def main() -> None:
    journal = Journal()
    for word in ["one", "two"]:
        entry = Entry(word)
        journal.append(entry)
        print("kept", entry.text, len(journal.entries))
    last = Entry("last")
    journal["z"] = last
    print(last.text, journal["z"])
    entries: list[Entry] = []
    first = Entry("first")
    entries.append(first)
    print(first.text, len(entries))


if __name__ == "__main__":
    main()
