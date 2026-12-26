import string
from collections.abc import Callable
from html.parser import HTMLParser
from typing import Self

from typethon import inout


class Pages(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def handle_starttag(self: inout[Self], tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.seen.append(f"start {tag} {attrs}")

    def handle_endtag(self: inout[Self], tag: str) -> None:
        self.seen.append(f"end {tag}")

    def handle_data(self: inout[Self], data: str) -> None:
        self.seen.append(f"data {data!r}")

    def handle_comment(self: inout[Self], data: str) -> None:
        self.seen.append(f"comment {data!r}")

    def handle_decl(self: inout[Self], decl: str) -> None:
        self.seen.append(f"decl {decl!r}")

    def handle_pi(self: inout[Self], data: str) -> None:
        self.seen.append(f"pi {data!r}")


def read_page(text: str) -> str:
    pages = Pages()
    pages.feed(text[:9])
    pages.feed(text[9:])
    pages.close()
    return repr(pages.seen)


def read_template(text: str) -> str:
    return repr(text.format(7, "ab", 2.5))


def read_percent(text: str) -> str:
    return repr(text % (7, "ab", 2.5))


def read_whole(text: str) -> str:
    return repr(format(-1234567, text))


def read_real(text: str) -> str:
    return repr(format(-1234.5678, text))


def read_text(text: str) -> str:
    return repr(format("aé가", text))


def read_words(text: str) -> str:
    return repr(string.Template(text).substitute(a="1", bc="2"))


PAGES: dict[str, Callable[[str], str]] = {
    "page": read_page,
    "template": read_template,
    "percent": read_percent,
    "whole": read_whole,
    "real": read_real,
    "text": read_text,
    "words": read_words,
}
