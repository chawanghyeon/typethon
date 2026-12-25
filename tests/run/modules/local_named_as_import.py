from dataclasses import dataclass, field
from datetime import date, time
from html import escape
from statistics import mean
from time import sleep


@dataclass
class P:
    xs: list[int] = field(default_factory=list)


def f(date: date, escape: bool, time: str) -> str:
    return f"{date} {escape} {time}"


def g(xs: list[int]) -> float:
    mean = sum(xs) / len(xs)
    return mean


def h() -> str:
    for field in ["a", "b"]:  # noqa: F402
        print(field)
    return escape("<") + str(mean([1.0, 2.0]))


def main() -> None:
    sleep(0)
    print(f(date(2020, 1, 2), True, "x"), g([1, 2]), h(), P(), time(1, 2))


if __name__ == "__main__":
    main()
