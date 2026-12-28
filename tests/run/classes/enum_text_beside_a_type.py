from enum import Enum


class Mode(str, Enum):  # noqa: UP042
    FAST = "fast"
    SLOW = "slow"

    def __str__(self) -> str:
        return f"<{self.value}>"


class Level(int, Enum):
    LOW = 1
    HIGH = 12

    def __str__(self) -> str:
        return self.name.lower()


def shown(mode: Mode) -> str:
    return f"{mode} {mode:>8} {mode!s:>8} {mode!r}"


def main() -> None:
    print(Mode.FAST, str(Mode.SLOW), Level.HIGH)
    for mode in Mode:
        print(shown(mode), mode.value)
    print(f"[{Level.HIGH:>5}] [{Level.LOW}]", "{:>8}|{}".format(Mode.FAST, Level.LOW))
    print("%s %s" % (Mode.FAST, Level.HIGH))
    print(Mode.FAST == "fast", [Mode.SLOW, Mode.FAST])


if __name__ == "__main__":
    main()
