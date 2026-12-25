from enum import Enum
from collections.abc import Callable


class Status(Enum):
    TODO = "todo"
    DONE = "done"


class Task:
    def __init__(self, title: str) -> None:
        self.title: str = title
        self.status: Status = Status.TODO


class Store:
    def __init__(self) -> None:
        self.tasks: dict[int, Task] = {}
        self.listeners: list[Callable[[str], None]] = []

    def on_change(self, fn):
        self.listeners.append(fn)

    def search(self, text=None, status=None):
        n = 0
        for t in self.tasks.values():
            if text and text not in t.title:
                continue
            if status and t.status != status:
                continue
            n += 1
        return n


def main() -> None:
    s = Store()
    print(s.search("a"), s.search(status=Status.DONE))


if __name__ == "__main__":
    main()
