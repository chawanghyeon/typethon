import csv
import io
import logging
import statistics
import tempfile
import textwrap
from datetime import datetime, time
from pathlib import Path
from random import random
from sys import stdout as output

log = logging.getLogger("x")


class Clock:
    def __init__(self, at: time) -> None:
        self.at: time = at


def math(n: int) -> int:
    return n + 1


def os(n: int) -> int:
    return n * 2


def re(text: str) -> str:
    return text[::-1]


def sys() -> str:
    return "sys"


def main() -> None:
    logging.basicConfig(level=logging.DEBUG, stream=output, format="%(name)s %(message)s")
    c = Clock(time(1, 2, 3))
    log.debug("%s %s", c.at, datetime(2020, 1, 2).time() < c.at)
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder) / "a.csv"
        p.write_text("a,b\n1,2\n")
        with p.open() as f:
            print(list(csv.reader(f)))
    print(math(1), os(2), re("abc"), sys(), statistics.stdev([1.0, 2.0, 4.0]), textwrap.fill("a b c d", 3))
    print(io.StringIO("x").read(), 0 <= random() < 1)


if __name__ == "__main__":
    main()
