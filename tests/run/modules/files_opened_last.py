import os
import shutil
import tempfile
from pathlib import Path
from pprint import pprint
from typing import TextIO


def opened(path: str, steps: list[int]) -> TextIO:
    print("opened after", len(steps))
    return open(path, "w")


def summary(path: str) -> str:
    print("read")
    return Path(path).read_text().upper()


def printed(kept: Path) -> None:
    print(summary(str(kept)), 1, file=opened("other", [1]), end="!\n")
    print(repr(Path("other").read_text()))
    pprint([summary(str(kept))], stream=opened("other", [1, 2]))
    print(repr(Path("other").read_text()))
    try:
        print(summary("missing"), file=open(kept, "w"))
    except FileNotFoundError as e:
        print(e)
    print(repr(kept.read_text()))


def copied(kept: Path) -> None:
    try:
        shutil.copyfileobj(open("missing", "rb"), open(kept, "wb"))
    except FileNotFoundError as e:
        print(e)
    print(kept.read_bytes())
    shutil.copyfileobj(open(kept, "rb"), open("copy", "wb"))
    print(Path("copy").read_bytes())


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)
        kept = Path("kept")
        kept.write_text("precious")
        printed(kept)
        copied(kept)
        os.chdir("/")


if __name__ == "__main__":
    main()
