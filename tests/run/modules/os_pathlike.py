import os
from os import PathLike
from pathlib import Path


def size(path: str | os.PathLike[str]) -> int:
    with open(path) as f:
        return len(f.read())


def stem(path: PathLike[str]) -> str:
    return Path(path).stem


def plain(path: str | os.PathLike | None = None) -> str:
    return "none" if path is None else os.fspath(path)


def entry_names(folder: str) -> int:
    return sum(1 for entry in os.scandir(folder) if named(entry))


def named(entry: "os.DirEntry[str]") -> "bool":
    return entry.name != ""


def main() -> None:
    p = Path("pl_one.txt")
    p.write_text("abc")
    print(size(p), size("pl_one.txt"), stem(p), plain(p), plain("a"), plain())
    print(entry_names(str(p.parent)) >= 0)
    os.remove(p)


if __name__ == "__main__":
    main()
