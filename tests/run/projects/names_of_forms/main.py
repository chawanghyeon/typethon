from enum import Enum, auto

import lists
from lists import field, unique


class Level(Enum):
    LOW = auto()
    HIGH = auto()


def contextmanager(level: Level) -> str:
    return f"managed {level.name}"


def main() -> None:
    print(unique(["b", "a", "b"]), lists.auto(3), field("x"))
    print(contextmanager(Level.HIGH), Level.HIGH.value)


if __name__ == "__main__":
    main()
