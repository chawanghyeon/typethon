import copy
from dataclasses import dataclass, replace


@dataclass
class Float:
    number: int
    theme: str
    wide: float = 1.0


class Yard:
    def __init__(self) -> None:
        self.held: Float = Float(1, "a")

    @property
    def fresh(self) -> Float:
        print("fresh")
        return Float(9, "p")


def made(theme: str) -> Float:
    print("made", theme)
    return Float(3, theme)


def number() -> int:
    print("number")
    return 7


def main() -> None:
    floats = [Float(1, "x"), Float(2, "y")]
    print(replace(made("z"), number=number()))
    print(replace(copy.deepcopy(floats[0]), number=number()), replace(floats[number() - 6], theme="q"))
    print([replace(made(t), wide=2.0) for t in "ab"], replace(replace(floats[0], number=5), theme="w"))
    yard = Yard()
    print(replace(yard.fresh, number=number()), replace(yard.held, number=2))
    print(list(map(lambda f: replace(f, number=0), floats)))


if __name__ == "__main__":
    main()
