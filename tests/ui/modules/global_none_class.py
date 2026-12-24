import json
from typing import Any


class Store:
    def __init__(self, name: str) -> None:
        self.name: str = name


current = None
level = None
settings = None
names = None


def get_store() -> Store:
    global current
    if current is None:
        current = Store("main")
    return Store(current.name)


def set_level(value: int) -> None:
    global level
    level = value


def load() -> None:
    global settings, names
    settings = json.loads('{"a": 1}')
    names = ["a", "b"]


def main() -> None:
    print(get_store().name)
    set_level(3)
    print(level)
    load()
    print(settings, names)


if __name__ == "__main__":
    main()
