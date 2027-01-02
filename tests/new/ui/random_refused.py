import random


class Dice(random.Random):
    def roll(self) -> int:
        return 4


def main() -> None:
    random.seed("text")
    print(random.choice({1, 2, 3}))
    print(random.sample({1, 2, 3}, 2))
    print(random.SystemRandom().random())
    print(random.getstate())
    print(random.choices([1, 2], weights=None))
    random.shuffle((1, 2))
    print(random.triangular(mode="x"))


if __name__ == "__main__":
    main()
