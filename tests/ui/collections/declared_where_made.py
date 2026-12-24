import json
from dataclasses import dataclass
from typing import Any

from typethon import inout


@dataclass
class File:
    name: str


def send(files: list[File | str] | None = None) -> int:
    return len(files or [])


def change(d: inout[dict[str, Any]]) -> None:
    d["x"] = 1


def load(text: str | None) -> dict[str, Any]:
    payload = {}
    if text:
        payload = json.loads(text)
    return payload


def rows(text: str | None) -> int:
    found = []
    if text:
        found = json.loads(text)
    return len(found)


def main() -> None:
    d = {"a": "b"}
    change(d)
    print(d)
    files = ["a"]
    print(send(files))
    more = []
    for x in "ab":
        more.append(x)
    print(send(more), load(None), load("{}"), rows("[1]"))


if __name__ == "__main__":
    main()
