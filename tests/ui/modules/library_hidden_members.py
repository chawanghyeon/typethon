import logging
import re
import sqlite3
import urllib.request
import zipfile
from asyncio import Semaphore
from collections import Counter, OrderedDict, deque
from fractions import Fraction
from html.parser import HTMLParser
from io import StringIO
from typing import Self

from typethon import inout


class Reader(HTMLParser):
    def close(self: inout[Self]) -> None:
        self.pos = 3
        print(self.text)


def read_fields(log: logging.Logger, found: re.Pattern[str]) -> None:
    print(log.number)
    print(found.pid)
    print(Fraction(1, 2).top)
    print(deque([1]).items)
    print(Counter("ab").counts)
    print(StringIO("a").tail)


def store_fields(half: Fraction, buffer: inout[StringIO], table: inout[OrderedDict[str, int]]) -> None:
    half.bottom = 0
    buffer.pos = -5
    table.data = {}


def call_methods(half: Fraction, words: Counter[str]) -> None:
    print(half.hash_value())
    print(words.get_or("a", 1))
    print(words.update__pairs([("a", 1)]))


def spell_marks(half: Fraction) -> None:
    print(half.ttw__top)
    print(half._top)


def match_fields(half: Fraction) -> int:
    match half:
        case Fraction(top=1):
            return 1
        case _:
            return 0


def make_objects(info: zipfile.ZipInfo) -> None:
    print(zipfile.ZipExtFile(b"", info))
    print(sqlite3.Connection(3))
    print(Fraction(1, 2, coprime=True))
    print(Semaphore(1, bounded=True).locked())


def make_pattern() -> None:
    print(re.Pattern(5))


def name_classes() -> None:
    print(RePattern(1))
    print(hasattr(Fraction(1, 2), "top"))


def main() -> None:
    Reader().close()
    print(urllib.request.urlopen("http://localhost").address)


if __name__ == "__main__":
    main()
