LIMIT = 3
SCALE: float = 2.5
NAME = "typethon"
GRID = (LIMIT, LIMIT * 2)
NEGATIVE = -LIMIT


def scaled(x: float) -> float:
    return x * SCALE


def main() -> None:
    for i in range(LIMIT):
        print(i, scaled(float(i)))
    print(NAME.upper(), len(NAME), GRID, NEGATIVE)
    width, height = GRID
    print(width * height)
    assert LIMIT == 3
    assert len(NAME) > 0, f"empty {NAME}"


if __name__ == "__main__":
    main()
