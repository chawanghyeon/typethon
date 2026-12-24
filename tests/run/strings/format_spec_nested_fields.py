from enum import Enum, IntEnum, StrEnum


class Level(IntEnum):
    LOW = 1
    HIGH = 20


class Tag(StrEnum):
    RED = "red"


class Shade(Enum):
    DARK = 1


def told(name: str, value: int) -> int:
    print("made", name)
    return value


def word(text: str) -> str:
    print("word", text)
    return text


def table(rows: list[tuple[str, float]], width: int, places: int) -> None:
    for name, amount in rows:
        print(f"{name:<{width}}|{amount:>{width}.{places}f}|{amount:{'+'}{width + 2},.{places}f}|")


def main() -> None:
    table([("apple", 1.5), ("banana", 1234.25)], 9, 2)
    fill, align, n, x = "*", "^", 42, 3.14159
    print(f"{n:{fill}{align}{8}}", f"{x:{'.2f'}}", f"{'ab':{fill}>{5}}", f"{True:{4}}", f"{n:{n % 10}d}")
    missing = word("found") if n > 99 else None
    print(f"{[1, 2]!s:{10}}|", f"{'a'!r:>{6}}|", f"{missing!s:>{6}}|", f"{n!r:<{5}}|")
    print(f"{Level.HIGH:{5}}|", f"{Tag.RED:>{5}}|", f"{Shade.DARK!s:>{12}}|")
    print(f"{told('value', 7):{told('width', 4)}}", f"{told('next', 8)}")
    print("{:{}}|{:>{}}".format(n, 5, "ab", 4), "{0:{1}}|{0:{2}}".format(n, 6, 3), "{x:.{p}f}".format(x=x, p=3))
    print("{:{}}|{:{}}|{}".format(told("a", 1), told("b", 4), word("c"), word(">5"), told("d", 5)))
    print("{!r:>{}}|{:{}{}}".format("q", 6, 5, "0", 4))
    sizes = {"w": 7, "v": 12}
    print("{v:{w}}|{v:<{w}}|".format_map(sizes))
    try:
        print("{:{}}{}".format(told("one", 1), "bad", told("two", 2)))
    except ValueError as e:
        print(e)
    try:
        print(f"{n:{'.' + word('q')}}")
    except ValueError as e:
        print(e)
    width = 6
    spec = f">{width}"
    print(format("ab", spec), format(1.5, spec + ".2f"), format(3, spec), format(told("last", 3), ""))


if __name__ == "__main__":
    main()
