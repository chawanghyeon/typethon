import datetime
import os
import sys
from pathlib import Path


def shown(path: Path) -> str:
    return os.fspath(path)


def main() -> None:
    print(datetime.MINYEAR, datetime.MAXYEAR, datetime.date(datetime.MAXYEAR, 12, 31))
    print(shown(Path("a") / "b"), os.fspath("c/d"))
    print(sys.getdefaultencoding())


if __name__ == "__main__":
    main()
