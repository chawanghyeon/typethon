import os
import tempfile
from pathlib import Path
from typing import TextIO


def opened(path: str) -> TextIO:
    return open(path, "w")


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a")
        for n in range(3):
            print("line", n, file=opened(path))
            print(repr(Path(path).read_text()))
        print("last", file=open(path, "a"), end="")
        print(repr(Path(path).read_text()))


if __name__ == "__main__":
    main()
