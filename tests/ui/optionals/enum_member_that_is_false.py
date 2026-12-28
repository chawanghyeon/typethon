from enum import IntEnum, StrEnum


class Level(IntEnum):
    OFF = 0
    LOW = 1
    HIGH = 2


class Tag(StrEnum):
    NONE = ""
    NEW = "new"


def told(level: Level | None) -> str:
    if level:
        return f"on at {level.name}"
    return "silent"


def silent(level: Level, loud: bool) -> bool:
    return not (loud and level)


def tagged(tags: list[Tag]) -> list[str]:
    return [tag.name for tag in tags if tag]


def main() -> None:
    levels: list[Level | None] = [Level.OFF, Level.LOW, None, Level.HIGH]
    for level in levels:
        print(told(level))
    print(silent(Level.OFF, True), silent(Level.LOW, True), tagged([Tag.NONE, Tag.NEW]))


if __name__ == "__main__":
    main()
