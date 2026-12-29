from typing import Self

from typethon import inout


class Queue:
    def __init__(self) -> None:
        self.jobs: list[str] = ["a", "bb"]
        self.sizes: dict[str, int] = {"a": 1, "bb": 2}
        self.done: list[str] = []

    def run(self: inout[Self], job: str) -> None:
        self.done.append(job)
        if len(job) > 1:
            waiting = self.jobs
            waiting.append(job[1:])

    def grown(self: inout[Self], job: str) -> None:
        for name in self.jobs:
            self.sizes[name] = len(name + job)

    def every(self: inout[Self]) -> None:
        for job in self.jobs:
            self.run(job)

    def all_sizes(self: inout[Self]) -> None:
        for job, size in self.sizes.items():
            self.grown(job * size)


def main() -> None:
    q = Queue()
    q.every()
    q.all_sizes()
    print(q.done, q.sizes)


if __name__ == "__main__":
    main()
