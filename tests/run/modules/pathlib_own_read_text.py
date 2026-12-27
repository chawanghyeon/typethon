import tempfile
from pathlib import Path
from typing import Self

from typethon import inout


class Notes:
    def __init__(self) -> None:
        self.kept: dict[str, str] = {}

    def write_text(self: inout[Self], name: str, encoding: str = "ascii") -> None:
        self.kept[name] = encoding

    def read_text(self, encoding: str = "latin-1") -> str:
        return ", ".join(f"{name} {held} as {encoding}" for name, held in self.kept.items())


def main() -> None:
    notes = Notes()
    notes.write_text("a", "utf-8")
    notes.write_text("b", encoding="utf-8")
    notes.write_text("c")
    print(notes.read_text("utf-8"), notes.read_text(encoding="UTF-8"), notes.read_text(), sep="\n")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "text"
        print(path.write_text("é", encoding="utf-8"), path.read_text("utf-8"), path.read_bytes())


if __name__ == "__main__":
    main()
