from enum import Enum
from pathlib import Path


class Kind(Enum):
    A = "a"
    B = "b"


class File:
    def __init__(self, name: str) -> None:
        self.name: str = name


def sent(files: list[File | str] | None = None) -> int:
    return len(files or [])


def shown(item: File | str | Path) -> str:
    if isinstance(item, File):
        return item.name
    else:
        return str(item)
    return "?"


def ext(p: Path) -> str:
    extension = p.suffix[1:] if p.suffix.startswith(".") else (p.suffix or None)
    if extension is None:
        return "none"
    return extension


def kinded(k: Kind | str) -> str:
    return Kind(k).name


def main() -> None:
    names: list[File | str] = ["a", "b"]
    print(sent(files=names), shown(File("x")), shown(Path("p")), ext(Path("a.txt")), kinded("b"), kinded(Kind.A))


if __name__ == "__main__":
    main()
