import copy
from dataclasses import dataclass
from typing import Protocol, Self

from typethon import inout, own


class Task(Protocol):
    log: list[str]

    def run(self: inout[Self], x: int) -> int: ...


@dataclass
class Divide:
    by: int
    log: list[str]

    def run(self: inout[Self], x: int) -> int:
        self.log.append(f"{x} by {self.by}")
        if self.by == 0:
            raise ValueError("divides by zero: " + self.log[-1])
        return x // self.by


@dataclass
class Lookup:
    log: list[str]
    table: dict[int, int]

    def run(self: inout[Self], x: int) -> int:
        self.log.append("look up " + str(x))
        return self.table[x]


class Runner:
    def __init__(self, first: own[Task]) -> None:
        self.tasks: list[Task] = [first]

    def add(self: inout[Self], task: own[Task]) -> None:
        self.tasks.append(task)

    def run_all(self: inout[Self], x: int) -> list[str]:
        out: list[str] = []
        for i in range(len(self.tasks)):
            try:
                out.append(str(self.tasks[i].run(x)))
            except ValueError as e:
                out.append(f"ValueError {e}")
            except KeyError as e:
                out.append(f"KeyError {e}")
        return out


def main() -> None:
    runner = Runner(Divide(2, []))
    runner.add(Divide(0, ["made"]))
    runner.add(Lookup([], {4: 40}))
    print(runner.run_all(4))
    print(runner.run_all(5))
    print([t.log for t in runner.tasks])
    clone = copy.deepcopy(runner.tasks)
    print(clone == runner.tasks)
    clone[0].log.append("only in the copy")
    print(clone == runner.tasks, len(clone[0].log), len(runner.tasks[0].log))
    runner.tasks[0] = Lookup(["new"], {5: 50})
    gone = runner.tasks.pop()
    print(gone, gone.log)
    print(runner.run_all(5), runner.tasks)


if __name__ == "__main__":
    main()
