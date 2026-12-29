from enum import Enum, IntEnum, StrEnum


class Grade(IntEnum):
    A = 3
    B = 5
    C = 1


class Color(Enum):
    RED = "r"
    BLUE = "b"


class Word(StrEnum):
    Z = "z"
    Y = "y"


def main() -> None:
    print(list(Grade), tuple(Color), len(Color))
    print(sorted(Color, key=lambda c: c.value))
    print({c: 0 for c in Color}, set(Word) == {Word.Z, Word.Y})
    print([*Grade], ", ".join(Word))
    print(max(Grade), min(Grade))
    print(sorted(Word))
    print(max(Color, key=lambda c: c.name))
    print([g for g in reversed(Grade)], list(enumerate(Color)), list(zip(Color, Word, strict=False)))
    print(dict.fromkeys(Color, 1))


if __name__ == "__main__":
    main()
