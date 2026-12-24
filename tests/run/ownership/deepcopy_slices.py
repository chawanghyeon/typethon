import copy
from dataclasses import dataclass


@dataclass
class Task:
    name: str
    steps: list[int]


class Held:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("end", self.name)


def load() -> list[Task]:
    return [Task(name, [len(name)]) for name in ["wash", "dry", "iron", "fold"]]


def held() -> list[Held]:
    return [Held(name) for name in ["a", "b", "c", "d"]]


def first(tasks: list[Task], n: int) -> list[Task]:
    return copy.deepcopy(tasks[:n])


def smallest(tasks: list[Task], n: int) -> list[Task]:
    return copy.deepcopy(sorted(tasks, key=lambda t: t.name)[:n])


def made(n: int) -> list[Task]:
    return sorted(load(), key=lambda t: t.name)[:n]


def names(tasks: list[Task]) -> list[str]:
    return [t.name for t in tasks]


def main() -> None:
    tasks = load()
    some = first(tasks, 2)
    some[0].steps.append(9)
    some[1].name = "changed"
    print(names(some), names(tasks), tasks[0].steps)
    print(names(copy.deepcopy(tasks[::2])), names(copy.deepcopy(tasks[::-1])), names(copy.deepcopy(tasks[1:][:2])))
    print(names(smallest(tasks, 2)), names(made(3)))
    rows = [[1], [2], [3]]
    part = copy.deepcopy(rows[1:])
    part[0].append(5)
    print(part, rows)
    maybe: list[Task | None] = [None, Task("x", [])]
    print(len(copy.deepcopy(maybe[1:])))
    kept = load()[1:3]
    kept[0].name = "mine"
    print(names(kept), names(load()[::-2]), names(load()[9:]), names(load()[1:][:1]))
    last = held()[1:2]
    print("kept", last[0].name)
    print("done")


if __name__ == "__main__":
    main()
