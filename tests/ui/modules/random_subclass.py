import random


class Loaded(random.Random):
    def roll(self) -> int:
        return self.randint(1, 6)


def main() -> None:
    print(Loaded(1).roll())


if __name__ == "__main__":
    main()
