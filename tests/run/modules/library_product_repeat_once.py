from itertools import product


class Dice:
    @property
    def faces(self) -> list[int]:
        print("faces")
        return [1, 2]


def numbers() -> list[int]:
    print("numbers")
    return [1, 2]


def main() -> None:
    print(list(product(numbers(), repeat=2)))
    dice = Dice()
    print(list(product(dice.faces, repeat=2)))
    for a, b, c in product(dice.faces, repeat=3):
        print(a + b + c)


if __name__ == "__main__":
    main()
