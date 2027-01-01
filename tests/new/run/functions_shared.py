from collections.abc import Callable

from typethon import own

STEPS: dict[str, Callable[[int], int]] = {}


def counter(words: own[list[str]]) -> Callable[[int], int]:
    def step(n: int) -> int:
        words.append(str(n))
        first = words[0]
        if n > 0:
            STEPS["again"](n - 1)
        words.append("x" * 100)
        print(first, len(words))
        return len(words)

    return step


def tally() -> Callable[[], int]:
    n = 0

    def add() -> int:
        nonlocal n
        n += 1
        return n

    return add


class Box:
    def __init__(self, make: own[Callable[[], int]]) -> None:
        self.make: Callable[[], int] = make

    def twin(self) -> "Box":
        return Box(self.make)


def main() -> None:
    f = counter(["a", "b"])
    global STEPS
    STEPS["again"] = f
    print(f(3))
    t = tally()
    u = t
    print(t(), u(), t())
    box = Box(t)
    print(box.twin().make(), box.make(), u())
    many = [t, u, box.make]
    print([one() for one in many])
    del t, u, box
    print(many.pop()(), len(many))
    many = [lambda: 3] * 3
    print(sum([one() for one in many]))


if __name__ == "__main__":
    main()
