from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class Job:
    rank: int
    name: str
    tags: list[str] = field(default_factory=list)

    def __lt__(self, other: Job) -> bool:
        if self.rank == other.rank == 9:
            raise ValueError(self.name + other.name)
        return self.rank < other.rank


@dataclass
class Shop:
    jobs: dict[str, list[Job]] = field(default_factory=dict)

    def show(self) -> str:
        return ", ".join(
            f"{k}={[j.name for j in sorted(js)]}" for k, js in sorted(self.jobs.items(), key=lambda item: item[0]) if js
        )

    def counts(self) -> dict[str, int]:
        return {k.upper(): len(js) for k, js in sorted(self.jobs.items(), key=lambda p: (-len(p[1]), p[0]))}


def total(jobs: list[Job]) -> int:
    out = 0
    for i, job in enumerate(sorted(jobs, reverse=True)):
        out += i * job.rank
    for job in sorted(jobs)[:2]:
        out += job.rank
    first = min(job.rank for job in sorted(jobs))
    return out + first


def grouped(rows: list[tuple[str, int]]) -> None:
    by: defaultdict[str, list[int]] = defaultdict(list)
    for name, n in rows:
        by[name].append(n)
    for name, ns in sorted(by.items()):
        print(name, sum(ns), max(ns))
    for name, ns in sorted(by.items(), key=lambda pair: (-sum(pair[1]), pair[0])):
        twice = [n * 2 for n in ns]
        print(name, twice)
    for pair in sorted(by.items(), reverse=True):
        print(pair, pair[0], len(pair[1]))
    top = [(name, len(ns)) for name, ns in sorted(by.items())]
    print(top, [ns[0] for ns in sorted(by.values())])


def deleted() -> None:
    d = {f"key number {i}": [i] for i in range(12)}
    for i in range(0, 12, 2):
        del d[f"key number {i}"]
    for k, v in sorted(d.items(), key=lambda p: -p[1][0]):
        print(k, v)


def main() -> None:
    jobs = [Job(3, "c"), Job(1, "a", ["x" * 40]), Job(2, "b")]
    print(total(jobs), jobs)
    shop = Shop({"z": [Job(1, "q"), Job(0, "p")], "a": [], "m": [Job(5, "one")]})
    print(shop.show(), shop.counts())
    grouped([("b", 2), ("a", 1), ("b", 5), ("c" * 50, 4)])
    deleted()
    try:
        for job in sorted([Job(9, "x" * 40), Job(9, "y" * 40)]):
            print(job)
        bad = [Job(9, "k" * 40), Job(1, ""), Job(9, "l" * 40)]
        for job in sorted(bad):
            print(job)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
