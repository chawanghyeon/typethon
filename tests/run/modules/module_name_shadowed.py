from copy import deepcopy
from csv import reader
from json import dumps
from math import floor, pi
from os.path import join
from random import Random, choice
from re import sub
from struct import pack
from time import monotonic

from typethon import inout


def passed(time: float) -> bool:
    return monotonic() - time >= 0


def area(math: float) -> float:
    return pi * math * math + floor(math)


def under(os: str) -> str:
    return join("root", os)


def picked(random: int, names: list[str]) -> str:
    return choice(names) * random


def drawn(random: inout[Random], numbers: list[int]) -> int:
    return random.choice(numbers)


def spaced(re: str) -> str:
    return sub(r"\s+", " ", re.strip())


def rows(csv: str) -> list[list[str]]:
    return list(reader(csv.split("|")))


def written(json: str) -> str:
    return dumps([json.strip()])


def packed(struct: int) -> bytes:
    return pack("<I", struct)


def longer(copy: list[int]) -> list[int]:
    made = deepcopy(copy)
    made.append(len(copy))
    return made


def later(time: float) -> bool:
    def reached() -> bool:
        return monotonic() >= time

    return reached()


def looped(limit: int) -> int:
    total = 0
    for time in range(limit):
        if monotonic() > 0:
            total += time
    return total


def listed(limit: int) -> list[bool]:
    return [monotonic() >= time for time in range(limit)]


def main() -> None:
    rng = Random(5)
    print(passed(monotonic()), passed(time=monotonic()))
    print(area(2.0), under("leaf"), picked(2, ["ab"]))
    print(drawn(rng, list(range(1000))))
    print(spaced(" a \t b "), rows("a,1|b,2"), packed(258), written(" x "), longer([4, 5]))
    print(later(0.0), looped(4), listed(1))


if __name__ == "__main__":
    main()
