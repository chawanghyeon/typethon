BIG = 9223372036854775807
SMALL = -BIG - 1
HUGE = 1e308 * 10
TINY = -HUGE
WIDTH = 3 * 4 + 1
HALF = 7 / 2
PAIR = (WIDTH, "x" * 3)
SHIFTED = 1 << 62
GAP = 9 % -4


def scale(n: int, by: int = WIDTH * 2) -> int:
    return n * by


def main() -> None:
    print(BIG, SMALL, HUGE, TINY, HUGE - HUGE == HUGE - HUGE)
    print(WIDTH, HALF, PAIR, SHIFTED, GAP)
    print(scale(2), scale(2, 1))
    print(-1e999, 1e999)


if __name__ == "__main__":
    main()
