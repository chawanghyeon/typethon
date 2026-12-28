import tempfile
from pathlib import Path
from typing import TextIO


def save(path: str, text: str, more: bool) -> None:
    mode = "a" if more else "w"
    with open(path, mode, encoding="utf-8") as f:
        f.write(text)


def store(path: Path, data: bytes, overwrite: bool) -> int:
    if overwrite:
        mode = "wb"
    else:
        mode = "xb"
    with path.open(mode) as stream:
        return stream.write(data)


def touched(path: Path, kind: str) -> str:
    mode = "r+"
    if kind == "new":
        mode = "w+"
    elif kind == "end":
        mode = "a+"
    with open(path, mode=mode, newline="") as f:
        f.write(kind)
        f.seek(0)
        return f"{mode} {f.read()!r}"


def opened(path: str, write: bool) -> TextIO:
    return open(path, "w" if write else "r")


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        name = f"{folder}/a.txt"
        save(name, "one\n", False)
        save(name, "two\n", True)
        print(Path(name).read_text())
        save(name, "three\n", False)
        with opened(name, False) as f:
            print(f.read(), f.readable(), f.writable())
        raw = Path(folder) / "b.bin"
        print(store(raw, b"abc", False), store(raw, b"de", True), raw.read_bytes())
        try:
            store(raw, b"f", False)
        except FileExistsError:
            print("exists")
        for kind in ("new", "end", "in"):
            print(touched(raw, kind))


if __name__ == "__main__":
    main()
