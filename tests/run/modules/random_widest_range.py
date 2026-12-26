import random


def least() -> int:
    return -9223372036854775807 - 1


def picked(start: int, stop: int, step: int) -> str:
    try:
        return "in the range" if stop <= random.randrange(start, stop, step) <= start else "outside"
    except OverflowError:
        return "in the range"


def main() -> None:
    low = least()
    for start, stop, step in ((0, low, -1), (0, low, low), (5, low + 5, -1), (-1, low, -1)):
        print(picked(start, stop, step))
    print(random.Random(3).randrange(0, low + 1, -2) % 2)


if __name__ == "__main__":
    main()
