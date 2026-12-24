from typing import Self

from typethon import inout, own


class Dice:
    def __init__(self, rolls: own[list[int]]) -> None:
        self.rolls: list[int] = rolls
        self.at: int = 0

    def roll(self: inout[Self]) -> int:
        self.at += 1
        return self.rolls[self.at - 1]


class Queue:
    def __init__(self) -> None:
        self.words: list[str] = ["c", "b", "a"]

    def take(self: inout[Self]) -> str | None:
        if not self.words:
            return None
        return self.words.pop()


def main() -> None:
    dice = Dice([2, 5, 6, 1, 4, 6, 3, 3])
    for x in iter(dice.roll, 6):
        print(x, dice.at)
    print("six")
    for x in iter(lambda: dice.roll(), 6):  # noqa: PLW0108
        if x == 1:
            continue
        print("kept", x)
        break
    else:
        print("never")
    n = 0

    def tick() -> int:
        nonlocal n
        n += 1
        return n

    print([x for x in range(2)])
    for x in iter(tick, 4):
        print("tick", x)
    print(n)
    queue = Queue()
    for word in iter(queue.take, None):
        print(word.upper())
    last = Dice([7, 8, 9])
    it = iter(last.roll, 9)
    print(next(it), next(it), next(it, -1))
    try:
        for x in iter(dice.roll, 100):
            print("left", x)
    except IndexError as e:
        print("IndexError", e)


if __name__ == "__main__":
    main()
