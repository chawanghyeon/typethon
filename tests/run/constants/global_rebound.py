from dataclasses import dataclass


@dataclass
class Config:
    name: str
    level: int


COUNT = 0
TITLE = "start"
LOG: list[str] = []
CONFIG = Config("base", 1)
SQUARES = [n * n for n in range(4)]


def bump() -> None:
    global COUNT
    COUNT += 1


def retitle(title: str) -> None:
    global TITLE
    TITLE = title + "!"


def reset_log(first: str) -> None:
    global LOG
    LOG = [first, first]


def reconfigure(name: str) -> None:
    global CONFIG
    CONFIG = Config(name, CONFIG.level + 1)


def replace_squares(n: int) -> None:
    global SQUARES
    SQUARES = [i + n for i in SQUARES]


class Registry:
    def register(self, name: str) -> int:
        global COUNT, TITLE
        COUNT += 10
        TITLE = TITLE + name
        return COUNT


def main() -> None:
    print(COUNT, TITLE, LOG, CONFIG, SQUARES)
    bump()
    bump()
    retitle("new")
    reset_log("a")
    reconfigure("next")
    replace_squares(100)
    print(COUNT, TITLE, LOG, CONFIG, SQUARES)
    print(Registry().register("-r"), TITLE)
    reset_log("b")
    reconfigure("last")
    print(LOG, CONFIG)


if __name__ == "__main__":
    main()
