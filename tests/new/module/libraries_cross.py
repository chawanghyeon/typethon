import importlib.metadata
import random
import re
from collections.abc import Iterator
from dataclasses import dataclass
from http.client import BadStatusLine, HTTPMessage
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from urllib.error import HTTPError


class Card:
    def __init__(self, name: str) -> None:
        self.name: str = name


@dataclass(eq=False)
class Hand:
    first: Card
    size: int


def cards(all_cards: list[Card]) -> Iterator[Card]:
    for card in all_cards:
        yield card


def many(*rows: list[int]) -> int:
    return sum(len(row) for row in rows) + random.randint(1, 1)


def known() -> bool:
    return importlib.metadata.version("pytest") == version("pytest")


def unknown(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError as error:
        return f"{error} / {error.name}"


def starts(package: str) -> str:
    return files(package).joinpath("__init__.py").read_text()[:5]


def fails(how: str) -> None:
    if how == "package":
        version("no-such-thing")
    elif how == "pattern":
        re.compile("(" + how)
    elif how == "status":
        raise BadStatusLine("what")
    elif how == "http":
        raise HTTPError("http://a.test", 404, "Not Found", HTTPMessage(), None)
