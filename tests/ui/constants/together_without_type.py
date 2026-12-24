from typing import Final

LEFT, RIGHT = [], {}
OPEN, CLOSE = None, None
START = STOP = None
LIMIT: Final = None


def fill(n: int) -> None:
    global LEFT, RIGHT, OPEN, CLOSE, START, STOP
    LEFT.append(n)
    RIGHT[n] = n
    OPEN = n
    CLOSE = n
    START = n
    STOP = n


def main() -> None:
    fill(1)
    print(LEFT, RIGHT, OPEN, CLOSE, START, STOP, LIMIT)


if __name__ == "__main__":
    main()
