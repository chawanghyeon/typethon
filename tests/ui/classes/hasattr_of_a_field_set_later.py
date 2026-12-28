import json
from typing import Any


class Timer:
    def __init__(self) -> None:
        self.started: int = 0


class Bot:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def start(self) -> None:
        self.task = "running"

    def state(self) -> str:
        if hasattr(self, "task"):
            return "on"
        return "off"


class Cat:
    def __init__(self, name: str) -> None:
        self.name: str = name


def is_table(value: Any) -> bool:
    return hasattr(value, "items")


def named(error: ValueError) -> bool:
    return hasattr(error, "__cause__")


def main() -> None:
    bot = Bot("a")
    bot.start()
    cat = Cat("b")
    print(bot.state(), getattr(bot, "task", "none"), cat.name, Timer().started)
    print(hasattr(cat, "started"), is_table(json.loads("{}")))


if __name__ == "__main__":
    main()
