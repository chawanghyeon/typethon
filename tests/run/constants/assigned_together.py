def bounds() -> tuple[int, int]:
    return 3, 9


RED, GREEN, BLUE = range(3)
WIDTH, HEIGHT = 80, 24
(FIRST, SECOND), THIRD = (1, 2), "three"
LEFT = RIGHT = 0
OPEN = CLOSE = "|"
LOW, HIGH = bounds()
NAMES, SIZES = ["a", "b"], {"a": 1}
HEAD, *REST = [1, 2, 3]
START = STOP = max(LOW, 5)


def area(width: int = WIDTH, height: int = HEIGHT) -> int:
    return width * height


def main() -> None:
    print(RED, GREEN, BLUE, area(), area(2))
    print(FIRST, SECOND, THIRD, LEFT, RIGHT, OPEN + CLOSE)
    print(LOW, HIGH, NAMES, SIZES, HEAD, REST, START, STOP)
    a, b = range(4, 6)
    print(a, b)


if __name__ == "__main__":
    main()
