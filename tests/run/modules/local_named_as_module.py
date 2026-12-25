import html
import json
import string
import time
from datetime import datetime


class Parser:
    def __init__(self, html: str) -> None:
        self.html: str = html

    def size(self) -> int:
        return len(self.html)


def lower(html: str) -> str:
    head = html[:3].lower()
    return head


def count(string: str, time: float) -> str:
    return string.upper() + f"{time:.1f}"


def local() -> str:
    string = "ERROR : " + "x"
    return string + string


def escape(text: str) -> str:
    return html.escape(text) + string.digits


def keep(json: dict[str, int]) -> int:
    return sum(json.values())


def main() -> None:
    print(lower("<BODY>"), count("a", 1.25), local(), escape("<a>"), keep({"a": 1}), Parser("abc").size())
    print(json.dumps({"a": 1}), time.time() > 0, datetime(2020, 1, 2).year)


if __name__ == "__main__":
    main()
