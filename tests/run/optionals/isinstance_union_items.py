import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from typethon import own


@dataclass
class File:
    name: str


def ext(p: Path) -> str | None:
    e = p.suffix[1:] if p.suffix.startswith(".") else (p.suffix or None)
    return e


def names(items: own[list[File | str] | None]) -> list[str]:
    items = items or []
    out: list[str] = []
    for item in items:
        if isinstance(item, File):
            out.append(item.name)
        else:
            out.append(str(item))
    return out


def pick(size: str) -> tuple[int, float | str]:
    return (0, float(size)) if size.isdigit() else (1, size)


def texts(row: dict[str, Any]) -> list[str]:
    colors = copy.deepcopy(row.get("colors")) or []
    out: list[str] = colors
    return out


def main() -> None:
    print(ext(Path("a.txt")), ext(Path("a")))
    print(names([File("x"), "y"]), names(None))
    print(pick("12"), pick("x"))
    print(texts({"colors": ["a", "b"]}))
    v: list[File | str] = ["a"]
    print(names(v))
    w: list[File | str] = ["b"]
    print(names(w))


if __name__ == "__main__":
    main()
