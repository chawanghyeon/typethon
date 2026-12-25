from dataclasses import dataclass, field
from typing import Self

from typethon import inout, own


@dataclass
class Job:
    name: str


@dataclass
class History:
    jobs: list[Job] = field(default_factory=list)

    def add(self: inout[Self], job: own[Job]) -> None:
        self.jobs.append(job)
        self.jobs = self.jobs[-2:]

    def cut(self: inout[Self]) -> None:
        self.jobs = self.jobs[len(self.jobs) - 1 :]


def top(jobs: own[list[Job]], n: int) -> list[Job]:
    jobs = jobs[:n]
    return jobs


def main() -> None:
    rows = [Job("a"), Job("b"), Job("c"), Job("d")]
    if len(rows) > 2:
        rows = rows[1:]
    rows = rows[-2:]
    print(rows)
    print(top(rows, 1))
    xs = [[1], [2], [3], [4], [5]]
    for i in range(2):
        xs = xs[1:]
        print(i, xs)
    xs = xs[::-1]
    xs = xs[::2]
    print(xs)
    try:
        xs = xs[:: len(xs) - 2]
    except ValueError as e:
        print(e, xs)
    history = History()
    for name in "abc":
        history.add(Job(name))
    print(history)
    history.cut()
    print(history)


if __name__ == "__main__":
    main()
