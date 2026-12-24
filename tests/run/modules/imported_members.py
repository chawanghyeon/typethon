import sys
from copy import deepcopy
from math import floor, pi, sqrt
from os import curdir, getcwd, pardir
from os.path import basename, join
from sys import getrecursionlimit
from time import monotonic, sleep


class Clock:
    def __init__(self, start: float) -> None:
        self.start: float = start

    def later(self, time: float) -> float:
        return self.start + time


def waited() -> bool:
    before = monotonic()
    sleep(0.001)
    return monotonic() > before


def main() -> None:
    time = Clock(1.5).later(2.0)
    rows = [[1], [2]]
    clone = deepcopy(rows)
    clone[0].append(3)
    print(time, waited(), rows, clone)
    print(floor(sqrt(17.0)), pi > 3)
    print(curdir, pardir, basename(getcwd()) != "", join("a", "b"))
    print(getrecursionlimit(), sys.getrecursionlimit())


if __name__ == "__main__":
    main()
