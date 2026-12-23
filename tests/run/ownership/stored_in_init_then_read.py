from dataclasses import dataclass, field
from typing import Self

from typethon import inout, own


def table_of(lengths: list[tuple[int, int]]) -> list[int]:
    table = [0] * 8
    for size, byte in lengths:
        table[size] = byte
    return table


class Decoder:
    def __init__(self, name: str, lengths: own[list[tuple[int, int]]]) -> None:
        self.name: str = name
        self.lengths: list[tuple[int, int]] = lengths
        lengths = self.lengths
        self.table: list[int] = table_of(lengths)
        self.counts: list[int] = [0] * 4
        for size, _ in lengths:
            self.counts[size] += 1
        self.title: str = f"{name} {len(lengths)}"


@dataclass
class Config:
    paths: list[str]
    limits: dict[str, int] = field(default_factory=dict)


class Server:
    def __init__(self, config: own[Config], extra: own[list[str]]) -> None:
        self.config: Config = config
        config = self.config
        self.sizes: list[int] = [len(path) for path in config.paths]
        self.extra: list[str] | None = extra
        extra = self.extra
        self.limit: int = config.limits.get("open", 0) + len(extra)

    def shown(self) -> str:
        return f"{self.config} {self.sizes} {self.extra} {self.limit}"


class Link:
    def __init__(self, before: own[Config | None], text: str) -> None:
        self.before: Config | None = before
        before = self.before
        self.text: str = f"{text} after {before}"
        self.known: bool = before is not None


class Holder:
    def __init__(self) -> None:
        self.last: Config | None = None

    def keep(self: inout[Self], config: own[Config | None]) -> None:
        self.last = config
        config = self.last
        print("kept", config)


class Unread:
    def __init__(self, items: own[list[int]]) -> None:
        total = sum(items)
        self.items: list[int] = items
        self.total: int = total


def main() -> None:
    decoder = Decoder("main", [(1, 7), (2, 9), (2, 11)])
    decoder.lengths.append((3, 1))
    print(decoder.title, decoder.table, decoder.counts, decoder.lengths)
    print(Server(Config(["/a", "/bc"], {"open": 5}), ["x"]).shown())
    for link in [Link(None, "first"), Link(Config(["/d"]), "second")]:
        print(link.text, link.known, link.before)
    holder = Holder()
    holder.keep(None)
    holder.keep(Config(["/e"]))
    print(holder.last)
    kept = Unread([1, 2])
    print(kept.items, kept.total)


if __name__ == "__main__":
    main()
