import re
from dataclasses import dataclass


class Factory:
    def make(self) -> str:
        return "plain"


class Asset(Factory):
    def make(self) -> str:
        return "asset"


class Part(Factory):
    def make(self) -> str:
        return "part"


@dataclass
class Row:
    name: str
    note: str | None


def number(text: str) -> int | str:
    value = int(text) if text.isdigit() else text
    return value


def group(text: str) -> str | None:
    match = re.search("(a)?(b)", text)
    return match.group(1) if match else ""


def split(text: str) -> list[str]:
    parts = [] if not text else text.split(",")
    return parts


def main() -> None:
    print(number("12"), number("x"), group("ab"), group("b"), group("z"), split(""), split("a,b"))
    row = Row("n", None)
    table = {"name": row.name, "note": row.note}
    print(table, [row.name, row.note], [row.note, row.name])
    shapes = {"a": Asset(), "p": Part()}
    print(shapes["a"].make(), shapes["p"].make(), [s.make() for s in [Asset(), Part(), Factory()]])
    chosen = Asset() if len(split("a")) == 1 else Part()
    print(chosen.make())
    data = b"x" if split("") else "y"
    print(data.upper() if isinstance(data, str) else data.decode())
    known = {} if not table else {"k": 1}
    seen = set() if table else {"k"}
    print(known, seen, (row.note or "none").upper())


if __name__ == "__main__":
    main()
