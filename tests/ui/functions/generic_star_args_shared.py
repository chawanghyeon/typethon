from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")


@dataclass
class Task:
    name: str


def held(*items: T) -> int:
    return len(items)


def main() -> None:
    tasks = [Task("a"), Task("b")]
    print(held([task for task in tasks]))
    print(tasks)


if __name__ == "__main__":
    main()
