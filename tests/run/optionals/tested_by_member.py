import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from typethon import own


class Fixer:
    LIMIT = 3
    NAMES = {"a": "b"}  # noqa: RUF012

    @staticmethod
    def one(x: int) -> int:
        return x + Fixer.LIMIT

    def two(self, text: str) -> str:
        return self.NAMES.get(text, text)


def rating(sku: dict[str, Any]) -> float | None:
    value = sku.get("rating")
    return float(value) if value not in (None, "") else None


def size_key(size: str) -> tuple[int, float | str]:
    return (0, float(size)) if re.fullmatch(r"\d+(\.\d+)?", size) else (1, size)


def ext(p: Path, x: str) -> str | None:
    return x[1:] if x.startswith(".") else (p.suffix or None)


def payload(name: str, pos: own[list[int]]) -> dict[str, Any]:
    node = {"id": "1", "name": name, "typeVersion": 1, "position": pos}
    return node


PRICES = {"a": {"unit": "x", "price": 0.5}, "b": {"unit": "y", "price": 1.5}}


@dataclass
class Row:
    tags: tuple[str, ...] = ()


def joined(colors: Any) -> str:  # noqa: ANN401
    names: list[str] = [c["name"] for c in colors]
    return " | ".join(names)


def main() -> None:
    print(Fixer.one(2), Fixer().two("a"))
    print(rating({"rating": "4.5"}), rating({"rating": ""}), rating({}))
    print(size_key("3.5"), size_key("M"))
    print(ext(Path("a.py"), ".x"), ext(Path("a.py"), "x"), ext(Path("a"), "x"))
    print(payload("n", [1, 2]), PRICES["a"]["price"])
    print(Row(), joined([{"name": "red"}, {"name": "blue"}]))


if __name__ == "__main__":
    main()
