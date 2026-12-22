from enum import Enum, IntEnum, StrEnum, auto


class Color(Enum):
    RED = 1
    GREEN = 2
    BLUE = 3
    CRIMSON = RED

    def label(self) -> str:
        return self.name.lower()

    def tagged(self, words: list[str]) -> list[str]:
        return [word + "-" + self.label() for word in words]

    def next(self) -> "Color":
        if self is Color.RED:
            return Color.GREEN
        if self == Color.GREEN:
            return Color.BLUE
        return Color.RED

    @property
    def shout(self) -> str:
        return self.name + "!"

    @staticmethod
    def count() -> int:
        return len(Color)

    @classmethod
    def parse(cls, text: str) -> "Color":
        return cls[text.upper()]

    @classmethod
    def names(cls) -> list[str]:
        return [m.name for m in cls]


class Level(Enum):
    LOW = "low"
    HIGH = "high"

    def __str__(self) -> str:
        return f"<{self.value}>"


class Size(IntEnum):
    SMALL = auto()
    LARGE = auto()

    def double(self) -> int:
        return self.value * 2


class Mode(StrEnum):
    FAST = auto()
    SLOW = auto()

    @property
    def loud(self) -> str:
        return self.value.upper()


def describe(c: Color) -> str:
    return c.label() + "/" + c.shout


def main() -> None:
    c = Color.GREEN
    print(c.label(), c.shout, c.next().label(), Color.BLUE.next().label(), Color.RED.next() == Color.GREEN)
    print(c.tagged(["a", "b"]), Color.tagged(c, ["x"]), describe(Color.BLUE))
    print(Color.count(), len(Color), Color.CRIMSON is Color.RED, Color.CRIMSON.name, Color.names())
    print(Color.parse("blue"), Color["RED"], Color["CRIMSON"], Color(3))
    print(Color.RED in Color, [m.label() for m in Color])
    try:
        print(Color["PURPLE"])
    except KeyError as e:
        print("missing", e)
    print(Level.LOW, f"{Level.HIGH}", str(Level.LOW), repr(Level.LOW), [Level.LOW], f"[{Level.HIGH:>8}]")
    print(Level.LOW.value, Level("high"), Level.LOW.name)
    print(Size.SMALL.double(), Size.LARGE.double(), Size.LARGE.value)
    print(Mode.FAST, Mode.SLOW.loud, f"{Mode.SLOW}", repr(Mode.FAST), Mode.FAST.value)


if __name__ == "__main__":
    main()
