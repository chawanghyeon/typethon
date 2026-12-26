import logging
import re
from collections import Counter, deque
from dataclasses import dataclass, field
from fractions import Fraction
from html.parser import HTMLParser
from io import StringIO
from typing import Self

from typethon import inout, own


class RePattern:
    def __init__(self, pid: int) -> None:
        self.pid: int = pid


class ReMatch:
    def __init__(self, spans: own[list[int]]) -> None:
        self.spans: list[int] = spans


class HttpRaw:
    def __init__(self, handle: int) -> None:
        self.handle: int = handle


@dataclass
class JsonDecoder:
    pos: int
    items: list[str] = field(default_factory=list)


class Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.text: str = ""
        self.pos: int = 0
        self.data: list[str] = []

    def handle_data(self: inout[Self], data: str) -> None:
        self.pos += 1
        self.data.append(data)
        self.text += data.upper()

    def goahead_data(self) -> str:
        return "its own " + self.text


class Bag:
    def __init__(self) -> None:
        self.items: deque[int] = deque()
        self.counts: Counter[str] = Counter()
        self.limit: int = 3
        self.top: Fraction = Fraction(1, 2)

    def get_or(self, key: str, default: int) -> int:
        return self.counts.get(key, default)


class Level:
    def __init__(self, number: int) -> None:
        self.number: int = number

    def is_a(self) -> str:
        return f"level {self.number}"


def main() -> None:
    print(RePattern(3).pid, re.compile("a+").findall("caat"), ReMatch([1, 2]).spans, HttpRaw(4).handle)
    print(JsonDecoder(1), JsonDecoder(1) == JsonDecoder(1, []))
    reader = Reader()
    reader.feed("<p>one &amp; two</p>")
    reader.close()
    print(reader.pos, reader.data, reader.text, reader.goahead_data())
    bag = Bag()
    bag.items.append(4)
    bag.counts.update(["a", "b", "a"])
    print(bag.items, bag.counts, bag.get_or("a", 0), bag.get_or("z", 7), bag.limit, bag.top.numerator)
    print(Level(logging.WARNING).is_a(), logging.getLogger("x").name)
    buffer = StringIO("one\ntwo\n")
    pos, tail = buffer.tell(), buffer.readline()
    print(pos, repr(tail), buffer.tell())


if __name__ == "__main__":
    main()
