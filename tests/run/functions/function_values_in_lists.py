from collections.abc import Callable
from dataclasses import dataclass

from typethon import own


@dataclass
class Task:
    name: str
    steps: list[Callable[[str], str]]


def shout(s: str) -> str:
    return s.upper() + "!"


def wrap(open_: str, close: str) -> Callable[[str], str]:
    def inner(s: str) -> str:
        return open_ + s + close

    return inner


def run(task: Task, text: str) -> str:
    for step in task.steps:
        text = step(text)
    return text


def counted(words: own[list[str]]) -> Callable[[], int]:
    return lambda: len(words)


def main() -> None:
    task = Task("demo", [shout, wrap("[", "]"), wrap("<", ">")])
    print(task.name, run(task, "hi"))
    copy = Task("again", [*task.steps, shout])
    print(run(copy, "yo"))
    print(len(task.steps), len(copy.steps))
    size = counted(["a", "b", "c"])
    print(size(), size())
    maybe: Callable[[str], str] | None = wrap("(", ")")
    if maybe is not None:
        print(maybe("x"))
    maybe = None
    print(maybe is None)


if __name__ == "__main__":
    main()
