from enum import IntEnum


class Level(IntEnum):
    OFF = 0
    LOW = 1


def chosen(level: Level | None) -> Level:
    return level or Level.LOW


def main() -> None:
    print(chosen(None).name, chosen(Level.OFF).name)


if __name__ == "__main__":
    main()
